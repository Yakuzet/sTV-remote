package io.github.stvremote.widget;

import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;
import android.util.SparseBooleanArray;
import android.util.TypedValue;
import android.view.ViewGroup;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** Opens when a widget is added (or reconfigured): pick which remote buttons it shows. */
public class WidgetConfigActivity extends Activity {
    private int widgetId = AppWidgetManager.INVALID_APPWIDGET_ID;
    private int slots = 4;
    private final List<JSONObject> choices = new ArrayList<>();
    private ListView list;
    private TextView title;
    private Spinner taps;

    /** Spinner position -> power taps that open the app (0 = off). */
    private static final int[] TAP_CHOICES = {0, 2, 3, 4, 5};

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setResult(RESULT_CANCELED);  // backing out must not leave an empty widget
        Bundle extras = getIntent().getExtras();
        if (extras != null) {
            widgetId = extras.getInt(AppWidgetManager.EXTRA_APPWIDGET_ID, widgetId);
        }
        if (widgetId == AppWidgetManager.INVALID_APPWIDGET_ID) {
            finish();
            return;
        }
        slots = RemoteWidget.slotsFor(this, widgetId);
        buildUi();
        new Thread(this::loadButtons, "stv-widget-config").start();
    }

    private int dp(int value) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value,
                getResources().getDisplayMetrics());
    }

    private void buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(16), dp(20), dp(12));

        title = new TextView(this);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        title.setText("Tuşlar yükleniyor…");
        root.addView(title);

        TextView hint = new TextView(this);
        hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        hint.setPadding(0, dp(4), 0, dp(8));
        hint.setText(slots == 1
                ? "1x1 widget'ta gösterilecek tuşu seçin."
                : "2x2 widget'ta gösterilecek en fazla 4 tuşu seçin. Sıra, kumandadaki sıradır.");
        root.addView(hint);

        list = new ListView(this);
        list.setChoiceMode(slots == 1 ? ListView.CHOICE_MODE_SINGLE : ListView.CHOICE_MODE_MULTIPLE);
        list.setOnItemClickListener((parent, view, position, id) -> enforceLimit(position));
        root.addView(list, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(300)));

        TextView tapsLabel = new TextView(this);
        tapsLabel.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tapsLabel.setPadding(0, dp(10), 0, 0);
        tapsLabel.setText("Güç tuşuna art arda kaç dokunuş uygulamayı açsın?");
        root.addView(tapsLabel);

        taps = new Spinner(this);
        taps.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item,
                new String[] {"Kapalı (güç tuşu beklemeden çalışır)", "2 kez", "3 kez", "4 kez", "5 kez"}));
        int current = RemoteWidget.tapsToOpen(this, widgetId);
        for (int i = 0; i < TAP_CHOICES.length; i++) {
            if (TAP_CHOICES[i] == current) taps.setSelection(i);
        }
        root.addView(taps);

        Button ok = new Button(this);
        ok.setText("Widget'ı ekle");
        ok.setOnClickListener(v -> save());
        root.addView(ok);
        setContentView(root);
    }

    private void loadButtons() {
        String json;
        try {
            json = PythonBridge.buttons(this);
        } catch (Throwable t) {
            Log.e(RemoteWidget.TAG, "Could not load buttons", t);
            json = "[]";
        }
        final String data = json;
        runOnUiThread(() -> showButtons(data));
    }

    private void showButtons(String json) {
        List<String> labels = new ArrayList<>();
        try {
            JSONArray items = new JSONArray(json);
            for (int i = 0; i < items.length(); i++) {
                choices.add(items.getJSONObject(i));
                labels.add(items.getJSONObject(i).optString("title"));
            }
        } catch (JSONException e) {
            Log.e(RemoteWidget.TAG, "Bad button list", e);
        }
        title.setText(choices.isEmpty() ? "Kumandada tuş yok" : "Widget tuşları");
        list.setAdapter(new ArrayAdapter<>(this, slots == 1
                ? android.R.layout.simple_list_item_single_choice
                : android.R.layout.simple_list_item_multiple_choice, labels));

        // Reconfiguring: tick what the widget already shows.
        JSONArray current = RemoteWidget.buttons(this, widgetId);
        for (int i = 0; i < current.length(); i++) {
            JSONObject have = current.optJSONObject(i);
            for (int j = 0; j < choices.size(); j++) {
                JSONObject c = choices.get(j);
                if (c.optString("kind").equals(have.optString("kind"))
                        && c.optString("value").equals(have.optString("value"))
                        && c.optString("label").equals(have.optString("label"))) {
                    list.setItemChecked(j, true);
                    break;
                }
            }
        }
    }

    private List<Integer> checked() {
        List<Integer> out = new ArrayList<>();
        SparseBooleanArray marks = list.getCheckedItemPositions();
        for (int i = 0; i < choices.size(); i++) {
            if (marks != null && marks.get(i)) out.add(i);
        }
        return out;
    }

    private void enforceLimit(int position) {
        if (slots > 1 && list.isItemChecked(position) && checked().size() > slots) {
            list.setItemChecked(position, false);
            Toast.makeText(this, "En fazla " + slots + " tuş seçebilirsiniz.", Toast.LENGTH_SHORT).show();
        }
    }

    private void save() {
        List<Integer> picked = checked();
        if (picked.isEmpty()) {
            Toast.makeText(this, "En az bir tuş seçin.", Toast.LENGTH_SHORT).show();
            return;
        }
        JSONArray buttons = new JSONArray();
        for (int i : picked) {
            if (buttons.length() < slots) buttons.put(choices.get(i));
        }
        RemoteWidget.saveButtons(this, widgetId, buttons);
        RemoteWidget.saveTapsToOpen(this, widgetId, TAP_CHOICES[taps.getSelectedItemPosition()]);
        RemoteWidget.refresh(this, widgetId);
        Intent result = new Intent();
        result.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, widgetId);
        setResult(RESULT_OK, result);
        finish();
    }
}
