// Command dwsbridge is the Android-facing JSON-lines bridge for DWS.
//
// It must be built inside the DWS module (or a fork) because it imports
// internal/app. See tools/build_dws_bridge.sh for the reproducible build.
package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"github.com/DingTalk-Real-AI/dingtalk-workspace-cli/internal/app"
)

type request struct {
	ID              string   `json:"id"`
	Op              string   `json:"op"`
	ConversationID  string   `json:"conversationId"`
	ConversationIDs []string `json:"conversationIds"`
	Cursor          string   `json:"cursor"`
	Limit           int      `json:"limit"`
}

type errorInfo struct {
	Code    string `json:"code"`
	Message string `json:"message"`
}

type response struct {
	ID    string          `json:"id"`
	OK    bool            `json:"ok"`
	Data  json.RawMessage `json:"data,omitempty"`
	Error *errorInfo      `json:"error,omitempty"`
}

func prepareRuntimeDir() {
	configDir := strings.TrimSpace(os.Getenv("DWS_CONFIG_DIR"))
	if configDir == "" {
		return
	}
	// Keep runtime dir short: Android Unix socket paths are limited to 108
	// bytes. configDir is <app>/files/dws/config; use <app>/files/dws-tmp.
	filesDir := filepath.Dir(filepath.Dir(configDir))
	dir := filepath.Join(filesDir, "dws-tmp")
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return
	}
	if err := os.Chmod(dir, 0o700); err != nil {
		return
	}
	_ = os.Setenv("TMPDIR", dir)
	_ = os.Unsetenv("XDG_RUNTIME_DIR")
}

func main() {
	// DWS realtime re-executes its own executable to spawn hidden children
	// (`event _bus`, telemetry workers). Act as the full CLI for those calls.
	if len(os.Args) > 1 && os.Args[1] != "--jsonl" {
		os.Exit(app.Execute())
	}
	prepareRuntimeDir()
	// Android app processes have no /etc/resolv.conf; the pure-Go resolver
	// otherwise falls back to localhost:53. Use a reachable DNS server.
	net.DefaultResolver = &net.Resolver{
		PreferGo: true,
		Dial: func(ctx context.Context, network, address string) (net.Conn, error) {
			dialer := net.Dialer{Timeout: 5 * time.Second}
			return dialer.DialContext(ctx, "udp", "114.114.114.114:53")
		},
	}
	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 0, 64*1024), 4*1024*1024)
	encoder := json.NewEncoder(os.Stdout)
	for scanner.Scan() {
		line := strings.TrimSpace(scanner.Text())
		if line == "" {
			continue
		}
		var req request
		if err := json.Unmarshal([]byte(line), &req); err != nil {
			_ = encoder.Encode(response{OK: false, Error: &errorInfo{Code: "bad_request", Message: err.Error()}})
			continue
		}
		if req.Op == "subscribe" {
			// Acknowledge first, then stream DWS NDJSON events on stdout.
			_ = encoder.Encode(response{ID: req.ID, OK: true, Data: json.RawMessage(`{"subscribed":true}`)})
			runSubscribe(req)
			continue
		}
		_ = encoder.Encode(handle(req))
	}
}

func handle(req request) response {
	resp := response{ID: req.ID}
	switch req.Op {
	case "version":
		data, _ := json.Marshal(map[string]any{"version": app.RawVersion()})
		resp.OK = true
		resp.Data = data
	case "status":
		raw, err := runDWS([]string{"--format", "json", "auth", "status"})
		if err != nil {
			resp.Error = &errorInfo{Code: "auth_status_failed", Message: err.Error()}
			return resp
		}
		resp.OK = true
		resp.Data = normalizeStatus(raw)
	case "conversations":
		raw, err := runDWS([]string{"--format", "json", "chat", "list-all-conversations", "--limit", "100"})
		if err != nil {
			resp.Error = &errorInfo{Code: "conversations_failed", Message: err.Error()}
			return resp
		}
		resp.OK = true
		resp.Data = raw
	case "history":
		if strings.TrimSpace(req.ConversationID) == "" {
			resp.Error = &errorInfo{Code: "conversation_required", Message: "conversationId is required"}
			return resp
		}
		limit := req.Limit
		if limit <= 0 || limit > 100 {
			limit = 50
		}
		args := []string{
			"--format", "json",
			"chat", "message", "list",
			"--conversation-id", req.ConversationID,
			"--limit", strconv.Itoa(limit),
		}
		if cursor := normalizeCursor(req.Cursor); cursor != "" {
			args = append(args, "--time", cursor, "--direction", "older")
		}
		raw, err := runDWS(args)
		if err != nil {
			resp.Error = &errorInfo{Code: "history_failed", Message: err.Error()}
			return resp
		}
		resp.OK = true
		resp.Data = raw
	case "subscribe":
		resp.Error = &errorInfo{
			Code:    "stream_blocked",
			Message: "real-time Stream is not implemented in this bridge build; requires real DingTalk auth and a foreground service",
		}
	default:
		resp.Error = &errorInfo{Code: "unsupported_op", Message: "unsupported op: " + req.Op}
	}
	return resp
}

// normalizeCursor keeps DWS nextPage.time (RFC3339) precision, converts
// nextCursor (epoch millis) to RFC3339, and passes through the documented
// "yyyy-MM-dd HH:mm:ss" format accepted by `chat message list --time`.
func normalizeCursor(raw string) string {
	cursor := strings.TrimSpace(raw)
	if cursor == "" {
		return ""
	}
	for _, layout := range []string{time.RFC3339Nano, time.RFC3339} {
		if _, err := time.Parse(layout, cursor); err == nil {
			return cursor
		}
	}
	if millis, err := strconv.ParseInt(cursor, 10, 64); err == nil {
		return time.UnixMilli(millis).UTC().Format(time.RFC3339Nano)
	}
	return cursor
}

func runSubscribe(req request) {
	conversationID := strings.TrimSpace(req.ConversationID)
	if conversationID == "" && len(req.ConversationIDs) > 0 {
		conversationID = strings.TrimSpace(req.ConversationIDs[0])
	}
	if conversationID == "" {
		writeBridgeError("stream_failed", "conversationId is required")
		return
	}
	args := []string{
		"--format", "ndjson",
		"event", "+listen-im",
		"--kind", "group",
		"--events", "message",
		"--chat-id", conversationID,
	}
	root := app.NewRootCommand(context.Background())
	root.SetOut(os.Stdout)
	root.SetErr(os.Stderr)
	root.SetArgs(args)
	root.SilenceErrors = true
	root.SilenceUsage = true
	if err := root.ExecuteContext(context.Background()); err != nil {
		writeBridgeError("stream_failed", err.Error())
	}
}

func writeBridgeError(code, message string) {
	payload, _ := json.Marshal(map[string]any{
		"type":    "error",
		"code":    code,
		"message": message,
	})
	fmt.Fprintln(os.Stdout, string(payload))
}

func runDWS(args []string) (json.RawMessage, error) {
	root := app.NewRootCommand(context.Background())
	var stdout, stderr bytes.Buffer
	root.SetOut(&stdout)
	root.SetErr(&stderr)
	root.SetArgs(args)
	root.SilenceErrors = true
	root.SilenceUsage = true

	// Some DWS commands write JSON directly to os.Stdout instead of the
	// cobra writer. Capture it so the bridge protocol stays JSON-lines.
	origStdout := os.Stdout
	pipeReader, pipeWriter, pipeErr := os.Pipe()
	var captured bytes.Buffer
	captureDone := make(chan struct{})
	if pipeErr == nil {
		os.Stdout = pipeWriter
		go func() {
			_, _ = io.Copy(&captured, pipeReader)
			close(captureDone)
		}()
	} else {
		close(captureDone)
	}
	execErr := root.ExecuteContext(context.Background())
	if pipeErr == nil {
		_ = pipeWriter.Close()
		os.Stdout = origStdout
		<-captureDone
		_ = pipeReader.Close()
	}
	if execErr != nil {
		msg := strings.TrimSpace(stderr.String())
		if msg == "" {
			msg = strings.TrimSpace(captured.String())
		}
		if msg == "" {
			msg = execErr.Error()
		}
		return nil, fmt.Errorf("%s", msg)
	}
	out := bytes.TrimSpace(stdout.Bytes())
	if len(out) == 0 {
		out = bytes.TrimSpace(captured.Bytes())
	}
	if len(out) == 0 {
		return json.RawMessage(`{}`), nil
	}
	if !json.Valid(out) {
		return nil, fmt.Errorf("DWS returned non-JSON output")
	}
	return json.RawMessage(out), nil
}

// normalizeStatus maps DWS auth status into the stable status shape consumed
// by NativeDwsGateway. Unknown fields are preserved as raw.
func normalizeStatus(raw json.RawMessage) json.RawMessage {
	var value map[string]any
	if err := json.Unmarshal(raw, &value); err != nil {
		return raw
	}
	connected := false
	if v, ok := value["authenticated"].(bool); ok {
		connected = v
	}
	name := ""
	for _, key := range []string{"displayName", "userName", "corpName", "name"} {
		if s, ok := value[key].(string); ok && s != "" {
			name = s
			break
		}
	}
	message := ""
	if s, ok := value["message"].(string); ok {
		message = s
	}
	status := "disconnected"
	if connected {
		status = "connected"
	}
	normalized := map[string]any{
		"connected":   connected,
		"displayName": name,
		"status":      status,
		"message":     message,
		"version":     app.RawVersion(),
		"raw":         value,
	}
	data, _ := json.Marshal(normalized)
	return data
}
