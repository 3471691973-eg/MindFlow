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
	"net"
	"os"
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

func main() {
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
			"--page-all", "--page-limit", "20", "--max-items", strconv.Itoa(limit),
		}
		if strings.TrimSpace(req.Cursor) != "" {
			args = append(args, "--time", req.Cursor)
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
	if err := root.ExecuteContext(context.Background()); err != nil {
		msg := strings.TrimSpace(stderr.String())
		if msg == "" {
			msg = err.Error()
		}
		return nil, fmt.Errorf("%s", msg)
	}
	out := bytes.TrimSpace(stdout.Bytes())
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
