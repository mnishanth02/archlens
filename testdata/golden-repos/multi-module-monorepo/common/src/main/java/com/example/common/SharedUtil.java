package com.example.common;

/**
 * Shared utility class used across modules.
 */
public class SharedUtil {

    private SharedUtil() {
        // utility class
    }

    public static String normalize(String input) {
        if (input == null) {
            return "";
        }
        return input.trim().toLowerCase();
    }
}
