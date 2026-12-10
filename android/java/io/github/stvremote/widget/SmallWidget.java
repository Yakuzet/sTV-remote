package io.github.stvremote.widget;

import io.github.stvremote.stv_remote.R;

/** 1x1 widget: one button. */
public class SmallWidget extends RemoteWidget {
    @Override
    int slots() {
        return 1;
    }

    @Override
    int layout() {
        return R.layout.stv_widget_small;
    }
}
