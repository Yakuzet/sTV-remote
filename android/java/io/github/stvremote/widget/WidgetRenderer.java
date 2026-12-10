package io.github.stvremote.widget;

import android.content.Context;
import android.content.res.Resources;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Typeface;

import org.json.JSONObject;

/** Draws one widget button the same way the app draws it (shape, colour, icon, label). */
final class WidgetRenderer {
    private WidgetRenderer() {}

    static Bitmap draw(Context context, JSONObject b, int sizePx) {
        int size = Math.max(48, Math.min(sizePx, 480));
        Bitmap bmp = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bmp);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);

        String shape = b.optString("shape", "circle");
        String style = b.optString("style", "icon");
        boolean dark = b.optBoolean("dark", false);
        int fg = dark ? Color.rgb(32, 33, 36) : Color.rgb(238, 240, 243);

        float pad = size * 0.04f;
        RectF box = new RectF(pad, pad, size - pad, size - pad);
        float radius = "circle".equals(shape) ? box.width() / 2
                : "rounded".equals(shape) ? box.width() * 0.26f : box.width() * 0.1f;
        paint.setColor(parseColor(b.optString("bg"), Color.rgb(38, 42, 49)));
        canvas.drawRoundRect(box, radius, radius, paint);

        String label = b.optString("label");
        if (label.isEmpty()) label = b.optString("title");
        Bitmap icon = "text".equals(style) ? null : icon(context, b.optString("icon"), dark);

        if (icon != null && !"wide".equals(style)) {
            drawIcon(canvas, icon, size / 2f, size / 2f, size * 0.5f);
        } else if (icon != null) {  // icon with the name under it
            drawIcon(canvas, icon, size / 2f, size * 0.42f, size * 0.42f);
            drawLabel(canvas, label, size / 2f, size * 0.78f, size * 0.13f, box.width() * 0.8f, fg);
        } else {
            float textSize = label.length() <= 4 ? size * 0.24f : size * 0.17f;
            drawLabel(canvas, label, size / 2f, size / 2f, textSize, box.width() * 0.84f, fg);
        }
        return bmp;
    }

    private static int parseColor(String value, int fallback) {
        try {
            return Color.parseColor(value);
        } catch (IllegalArgumentException e) {
            return fallback;
        }
    }

    private static Bitmap icon(Context context, String name, boolean dark) {
        if (name == null || name.isEmpty()) return null;
        Resources res = context.getResources();
        String pkg = context.getPackageName();
        int id = 0;
        if (dark) id = res.getIdentifier("stv_" + name + "_dark", "drawable", pkg);
        if (id == 0) id = res.getIdentifier("stv_" + name, "drawable", pkg);
        return id == 0 ? null : BitmapFactory.decodeResource(res, id);
    }

    private static void drawIcon(Canvas canvas, Bitmap icon, float cx, float cy, float s) {
        RectF dst = new RectF(cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2);
        canvas.drawBitmap(icon, null, dst, new Paint(Paint.FILTER_BITMAP_FLAG | Paint.ANTI_ALIAS_FLAG));
    }

    private static void drawLabel(Canvas canvas, String text, float cx, float cy, float textSize,
                                  float maxWidth, int color) {
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setColor(color);
        p.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD));
        p.setTextAlign(Paint.Align.CENTER);
        p.setTextSize(textSize);
        while (textSize > 8 && p.measureText(text) > maxWidth) {
            textSize -= 1;
            p.setTextSize(textSize);
        }
        Rect bounds = new Rect();
        p.getTextBounds(text, 0, text.length(), bounds);
        canvas.drawText(text, cx, cy - bounds.exactCenterY(), p);
    }
}
