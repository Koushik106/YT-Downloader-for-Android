package com.koushik.flet_share_link;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.annotation.NonNull;

import io.flutter.embedding.engine.plugins.FlutterPlugin;
import io.flutter.plugin.common.MethodCall;
import io.flutter.plugin.common.MethodChannel;

public class FletShareLinkPlugin
        implements FlutterPlugin, MethodChannel.MethodCallHandler {
    private MethodChannel channel;
    private Context context;

    @Override
    public void onAttachedToEngine(@NonNull FlutterPluginBinding binding) {
        context = binding.getApplicationContext();
        channel = new MethodChannel(binding.getBinaryMessenger(), "flet_share_link");
        channel.setMethodCallHandler(this);
    }

    @Override
    public void onMethodCall(@NonNull MethodCall call,
                             @NonNull MethodChannel.Result result) {
        if (!"take".equals(call.method)) {
            result.notImplemented();
            return;
        }
        SharedPreferences preferences = context.getSharedPreferences(
                ShareActivity.PREFERENCES, Context.MODE_PRIVATE);
        String text = preferences.getString(ShareActivity.KEY, null);
        if (text != null) {
            preferences.edit().remove(ShareActivity.KEY).apply();
        }
        result.success(text);
    }

    @Override
    public void onDetachedFromEngine(@NonNull FlutterPluginBinding binding) {
        channel.setMethodCallHandler(null);
    }
}
