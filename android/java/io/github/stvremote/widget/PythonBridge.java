package io.github.stvremote.widget;

import android.content.Context;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;

/** Calls stv_remote/widget.py. Slow (starts Python, talks to the TV): never on the UI thread. */
final class PythonBridge {
    private PythonBridge() {}

    private static synchronized PyObject module(Context context) {
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(context.getApplicationContext()));
        }
        return Python.getInstance().getModule("stv_remote.widget");
    }

    /** Same folder as Toga's paths.config, where the app keeps config.json and the token. */
    private static String configDir(Context context) {
        return new File(context.getFilesDir(), "config").getAbsolutePath();
    }

    /** JSON list of the buttons that can be put on a widget. */
    static String buttons(Context context) {
        return module(context).callAttr("buttons_json", configDir(context)).toString();
    }

    /** Runs one button; returns "" on success or a message to show. */
    static String press(Context context, String buttonJson) {
        return module(context).callAttr("press", configDir(context), buttonJson).toString();
    }
}
