package com.mindflow.app.data.dws

import android.content.Context
import java.io.File

object DwsGatewayFactory {

    /**
     * The bridge binary must be packaged as a native library (or replaced by
     * an AAR/JNI binding). Without it we use the explicit mock gateway.
     */
    fun create(context: Context): DwsGateway {
        val bridge = File(context.applicationInfo.nativeLibraryDir, BRIDGE_NAME)
        if (!bridge.exists()) return MockDwsGateway()

        val base = File(context.filesDir, "dws")
        val config = File(base, "config").apply { mkdirs() }
        val keychain = File(base, "keychain").apply { mkdirs() }
        return NativeDwsGateway(
            bridgePath = bridge.absolutePath,
            configDir = config.absolutePath,
            keychainDir = keychain.absolutePath,
        )
    }

    private const val BRIDGE_NAME = "libdwsbridge.so"
}
