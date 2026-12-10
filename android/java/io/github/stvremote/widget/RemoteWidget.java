package io.github.stvremote.widget;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.util.Log;
import android.util.TypedValue;
import android.view.View;
import android.widget.RemoteViews;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.util.HashMap;
import java.util.Map;

import io.github.stvremote.stv_remote.R;

/**
 * Home-screen widget with 1 (1x1) or 4 (2x2) buttons picked from the remote.
 * Each widget keeps its own copy of the chosen buttons, so editing the remote
 * later does not change widgets that are already placed.
 */
public abstract class RemoteWidget extends AppWidgetProvider {
    static final String TAG = "stv-widget";
    static final String ACTION_PRESS = "io.github.stvremote.widget.PRESS";
    static final String EXTRA_SLOT = "slot";
    private static final String PREFS = "stv_widgets";

    /** Power taps closer together than this count as one series. */
    static final long TAP_GAP_MS = 500;
    /** Default for how many power taps in a row open the full app (0 = never). */
    static final int DEFAULT_TAPS_TO_OPEN = 3;

    /** Per power cell: {taps in the current series, time of last tap, series counter}. */
    private static final Map<String, long[]> TAPS = new HashMap<>();

    private static final int[] CELLS = {R.id.stv_cell0, R.id.stv_cell1, R.id.stv_cell2, R.id.stv_cell3};

    /** Number of buttons this widget size holds. */
    abstract int slots();

    abstract int layout();

    // ------------------------------------------------------------ storage
    static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static JSONArray buttons(Context context, int widgetId) {
        try {
            return new JSONArray(prefs(context).getString("w" + widgetId, "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    static void saveButtons(Context context, int widgetId, JSONArray buttons) {
        prefs(context).edit().putString("w" + widgetId, buttons.toString()).apply();
    }

    static int tapsToOpen(Context context, int widgetId) {
        return prefs(context).getInt("t" + widgetId, DEFAULT_TAPS_TO_OPEN);
    }

    static void saveTapsToOpen(Context context, int widgetId, int taps) {
        prefs(context).edit().putInt("t" + widgetId, taps).apply();
    }

    static int slotsFor(Context context, int widgetId) {
        android.appwidget.AppWidgetProviderInfo info =
                AppWidgetManager.getInstance(context).getAppWidgetInfo(widgetId);
        if (info != null && info.provider.getClassName().equals(SmallWidget.class.getName())) {
            return 1;
        }
        return 4;
    }

    /** Redraw one widget, whichever size it is. */
    static void refresh(Context context, int widgetId) {
        RemoteWidget provider = slotsFor(context, widgetId) == 1 ? new SmallWidget() : new LargeWidget();
        provider.render(context, AppWidgetManager.getInstance(context), widgetId);
    }

    // ------------------------------------------------------------ drawing
    void render(Context context, AppWidgetManager manager, int widgetId) {
        RemoteViews views = new RemoteViews(context.getPackageName(), layout());
        JSONArray buttons = buttons(context, widgetId);
        int cellPx = cellSizePx(context, manager, widgetId);
        for (int slot = 0; slot < slots(); slot++) {
            int cell = CELLS[slot];
            if (slot < buttons.length()) {
                views.setViewVisibility(cell, View.VISIBLE);
                views.setImageViewBitmap(cell,
                        WidgetRenderer.draw(context, buttons.optJSONObject(slot), cellPx));
                views.setOnClickPendingIntent(cell, pressIntent(context, widgetId, slot));
                views.setContentDescription(cell, buttons.optJSONObject(slot).optString("title"));
            } else {
                views.setViewVisibility(cell, View.INVISIBLE);
            }
        }
        manager.updateAppWidget(widgetId, views);
    }

    private int cellSizePx(Context context, AppWidgetManager manager, int widgetId) {
        Bundle options = manager.getAppWidgetOptions(widgetId);
        int wDp = options.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH, 0);
        int hDp = options.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_HEIGHT, 0);
        int perRow = slots() == 1 ? 1 : 2;
        int sideDp = Math.min(wDp, hDp) / perRow;
        if (sideDp <= 0) sideDp = slots() == 1 ? 64 : 60;
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, sideDp,
                context.getResources().getDisplayMetrics());
    }

    private PendingIntent pressIntent(Context context, int widgetId, int slot) {
        Intent intent = new Intent(context, getClass());
        intent.setAction(ACTION_PRESS);
        intent.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, widgetId);
        intent.putExtra(EXTRA_SLOT, slot);
        intent.setData(Uri.parse("stv-widget://" + widgetId + "/" + slot));  // keeps intents distinct
        return PendingIntent.getBroadcast(context, widgetId * 10 + slot, intent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    // ------------------------------------------------------------ events
    @Override
    public void onUpdate(Context context, AppWidgetManager manager, int[] widgetIds) {
        for (int id : widgetIds) render(context, manager, id);
    }

    @Override
    public void onAppWidgetOptionsChanged(Context context, AppWidgetManager manager, int widgetId,
                                          Bundle newOptions) {
        render(context, manager, widgetId);  // size changed: redraw sharper
    }

    @Override
    public void onDeleted(Context context, int[] widgetIds) {
        SharedPreferences.Editor editor = prefs(context).edit();
        for (int id : widgetIds) editor.remove("w" + id).remove("t" + id);
        editor.apply();
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        if (!ACTION_PRESS.equals(intent.getAction())) {
            super.onReceive(context, intent);
            return;
        }
        int widgetId = intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, -1);
        int slot = intent.getIntExtra(EXTRA_SLOT, -1);
        JSONArray buttons = buttons(context, widgetId);
        if (slot < 0 || slot >= buttons.length()) return;
        JSONObject entry = buttons.optJSONObject(slot);
        tick(context);
        final String button = entry.toString();
        final Context app = context.getApplicationContext();

        // Power waits briefly: fewer taps than the chosen count send power once,
        // that many taps open the app instead.
        final String key = widgetId + "/" + slot;
        final int tapsToOpen = tapsToOpen(context, widgetId);
        final long series;
        if ("power".equals(entry.optString("kind")) && tapsToOpen > 1) {
            synchronized (TAPS) {
                long now = SystemClock.uptimeMillis();
                long[] t = TAPS.get(key);
                if (t == null) TAPS.put(key, t = new long[3]);
                t[0] = now - t[1] > TAP_GAP_MS ? 1 : t[0] + 1;
                t[1] = now;
                series = ++t[2];
                if (t[0] >= tapsToOpen) {
                    t[0] = 0;
                    openApp(app);
                    return;
                }
            }
        } else {
            series = -1;
        }

        final PendingResult pending = goAsync();
        new Thread(() -> {
            if (series >= 0) {
                SystemClock.sleep(TAP_GAP_MS);
                synchronized (TAPS) {
                    if (TAPS.get(key)[2] != series) {  // a later tap took over
                        pending.finish();
                        return;
                    }
                }
            }
            String message;
            try {
                message = PythonBridge.press(app, button);
            } catch (Throwable t) {
                Log.e(TAG, "Widget press failed", t);
                message = "Hata: " + t.getMessage();
            }
            if (message != null && !message.isEmpty()) {
                final String text = message;
                new Handler(Looper.getMainLooper()).post(
                        () -> Toast.makeText(app, text, Toast.LENGTH_LONG).show());
            }
            pending.finish();
        }, "stv-widget-press").start();
    }

    /** Very short vibration, unless turned off in the app (ui_prefs.json). */
    static void tick(Context context) {
        try {
            File prefsFile = new File(PythonBridge.configDir(context), "ui_prefs.json");
            if (prefsFile.exists()) {
                StringBuilder text = new StringBuilder();
                try (BufferedReader in = new BufferedReader(new FileReader(prefsFile))) {
                    String line;
                    while ((line = in.readLine()) != null) text.append(line);
                }
                if (!new JSONObject(text.toString()).optBoolean("haptics", true)) return;
            }
            Vibrator vibrator;
            if (Build.VERSION.SDK_INT >= 31) {
                VibratorManager manager =
                        (VibratorManager) context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE);
                vibrator = manager == null ? null : manager.getDefaultVibrator();
            } else {
                vibrator = (Vibrator) context.getSystemService(Context.VIBRATOR_SERVICE);
            }
            if (vibrator == null || !vibrator.hasVibrator()) return;
            if (Build.VERSION.SDK_INT >= 26) {
                int amplitude = vibrator.hasAmplitudeControl() ? 80 : VibrationEffect.DEFAULT_AMPLITUDE;
                vibrator.vibrate(VibrationEffect.createOneShot(12, amplitude));
            } else {
                vibrator.vibrate(12);
            }
        } catch (Exception e) {
            Log.w(TAG, "No vibration", e);
        }
    }

    static void openApp(Context context) {
        Intent launch = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        if (launch == null) return;
        launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED);
        try {
            context.startActivity(launch);
        } catch (RuntimeException e) {
            Log.e(TAG, "Could not open the app", e);
            Toast.makeText(context, "Uygulama açılamadı", Toast.LENGTH_SHORT).show();
        }
    }

    static int[] allIds(Context context, Class<?> cls) {
        return AppWidgetManager.getInstance(context).getAppWidgetIds(new ComponentName(context, cls));
    }
}
