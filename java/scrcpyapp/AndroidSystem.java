package scrcpyapp;

import java.lang.reflect.Method;
import java.util.List;

/**
 * Reflection-only access to the Android framework.
 *
 * The helper runs as a plain app_process without SDK stubs on the classpath,
 * so every framework call must go through reflection.
 */
public final class AndroidSystem {

    /** PackageManager flags for GET_META_DATA. */
    private static final int GET_META_DATA = 128;

    private AndroidSystem() {
    }

    /** app_process threads have no Looper by default; the framework needs one. */
    public static void prepareBackgroundThread() throws Exception {
        Class<?> looperClass = Class.forName("android.os.Looper");
        looperClass.getMethod("prepare").invoke(null);
    }

    /** The system context, obtained via ActivityThread (no app needed). */
    public static Object systemContext() throws Exception {
        Class<?> activityThreadClass = Class.forName("android.app.ActivityThread");
        Object activityThread = activityThreadClass.getMethod("systemMain").invoke(null);
        return activityThreadClass.getMethod("getSystemContext").invoke(activityThread);
    }

    public static Object packageManager(Object context) throws Exception {
        return context.getClass().getMethod("getPackageManager").invoke(context);
    }

    @SuppressWarnings("unchecked")
    public static List<?> installedApplications(Object packageManager) throws Exception {
        return (List<?>) packageManager.getClass()
                .getMethod("getInstalledApplications", int.class)
                .invoke(packageManager, GET_META_DATA);
    }

    public static Class<?> applicationInfoClass() throws Exception {
        return Class.forName("android.content.pm.ApplicationInfo");
    }

    public static String packageNameOf(Object applicationInfo) throws Exception {
        Class<?> infoClass = applicationInfoClass();
        return (String) infoClass.getField("packageName").get(applicationInfo);
    }
}
