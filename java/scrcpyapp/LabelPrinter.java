package scrcpyapp;

import java.lang.reflect.Method;
import java.util.List;

/**
 * Prints "Label: &lt;package&gt;\t&lt;label&gt;" lines for all installed apps.
 *
 * Labels come from PackageManager.getApplicationLabel(), which resolves the
 * app name for the device's current locale (i.e. translated labels).
 */
public final class LabelPrinter {

    private LabelPrinter() {
    }

    public static void printAll(Object packageManager, List<?> apps) throws Exception {
        Class<?> infoClass = AndroidSystem.applicationInfoClass();
        Method getApplicationLabel =
                packageManager.getClass().getMethod("getApplicationLabel", infoClass);

        for (Object app : apps) {
            String packageName = AndroidSystem.packageNameOf(app);
            try {
                CharSequence label =
                        (CharSequence) getApplicationLabel.invoke(packageManager, app);
                String safeLabel = label.toString().replaceAll("[\\t\\r\\n]+", " ").trim();
                System.out.println("Label: " + packageName + "\t" + safeLabel);
            } catch (Exception e) {
                System.err.println("Failed to read label for: " + packageName);
            }
        }
    }
}
