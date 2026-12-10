package io.github.stvremote.widget;

import io.github.stvremote.stv_remote.R;

/** 2x2 widget: up to four buttons. */
public class LargeWidget extends RemoteWidget {
    @Override
    int slots() {
        return 4;
    }

    @Override
    int layout() {
        return R.layout.stv_widget_large;
    }
}
