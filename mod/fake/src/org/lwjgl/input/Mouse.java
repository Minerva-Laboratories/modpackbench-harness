package org.lwjgl.input;

/** Stands for the mouse. play/Screens.java moves it. */
public class Mouse {
    /** The turn of the wheel in the event: 120 for one step up, -120 for one down. */
    public static int wheel;
    /** The place of the pointer, counted from the lower left corner as the real one does. */
    public static int x;
    public static int y;
    /** The button of the event, or -1. */
    public static int event = -1;
    private static int down = -1;

    public static void press(int button) {
        event = button;
        down = button;
    }

    /** The event stays, and now says that the button goes up. */
    public static void release() {
        down = -1;
    }

    public static int getX() {
        return x;
    }

    public static int getY() {
        return y;
    }

    public static int getEventX() {
        return x;
    }

    public static int getEventY() {
        return y;
    }

    public static int getDWheel() {
        return wheel;
    }

    public static int getEventDWheel() {
        return wheel;
    }

    public static int getEventButton() {
        return event;
    }

    public static boolean getEventButtonState() {
        return event >= 0 && event == down;
    }

    public static boolean isButtonDown(int button) {
        return button >= 0 && button == down;
    }

    public static boolean isCreated() {
        return true;
    }
}
