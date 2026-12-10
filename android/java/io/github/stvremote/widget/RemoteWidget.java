package io.github.stvremote.widget;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.util.TypedValue;
import android.view.View;
import android.widget.RemoteViews;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;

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
        for (int id : widgetIds) editor.remove("w" + id);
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
        final String button = buttons.optJSONObject(slot).toString();
        final Context app = context.getApplicationContext();
        final PendingResult pending = goAsync();
        new Thread(() -> {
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

    static int[] allIds(Context context, Class<?> cls) {
        return AppWidgetManager.getInstance(context).getAppWidgetIds(new ComponentName(context, cls));
    }
}
