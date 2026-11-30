package com.koushik.flet_share_link;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;

/**
 * Invisible screen that Android opens for "Share". It stores the text, then
 * brings the main app forward. This keeps a single copy of the app running.
 */
public class ShareActivity extends Activity {
    static final String PREFERENCES = "flet_share_link";
    static final String KEY = "text";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Intent intent = getIntent();
        if (intent != null && Intent.ACTION_SEND.equals(intent.getAction())) {
            CharSequence text = intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
            if (text != null) {
                getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
                        .edit()
                        .putString(KEY, text.toString())
                        .commit();
                Intent open = getPackageManager()
                        .getLaunchIntentForPackage(getPackageName());
                if (open != null) {
                    open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(open);
                }
            }
        }
        finish();
    }
}
