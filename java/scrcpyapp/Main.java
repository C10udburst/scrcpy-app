package scrcpyapp;

import java.util.List;

/**
 * On-device helper that reports localized app labels and extracts launcher
 * icons for every installed application.
 *
 * Run via:
 *   adb shell "CLASSPATH=/data/local/tmp/icon-extractor.jar app_process /data/local/tmp scrcpyapp.Main"
 *
 * Output protocol (read by the desktop app):
 *   Label: <package>\t<localized label>   (one line per installed app)
 *   Extracted: <package>                  (one line per icon written)
 */
public final class Main {

    private static final String OUTPUT_DIR = "/data/local/tmp/ExtractedIcons";

    private Main() {
    }

    public static void main(String[] args) {
        System.out.println("Starting App Icon Extractor...");

        try {
            AndroidSystem.prepareBackgroundThread();

            Object context = AndroidSystem.systemContext();
            Object packageManager = AndroidSystem.packageManager(context);
            List<?> apps = AndroidSystem.installedApplications(packageManager);

            System.out.println("Found " + apps.size() + " apps. Extracting icons...");

            LabelPrinter.printAll(packageManager, apps);
            IconExtractor.extractAll(packageManager, apps, OUTPUT_DIR);

            System.out.println("Finished! Icons saved to " + OUTPUT_DIR + "/");
        } catch (Exception e) {
            e.printStackTrace();
        }
    }
}
