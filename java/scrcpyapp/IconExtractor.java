package scrcpyapp;

import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.List;

/**
 * Renders each app's launcher icon to a PNG under the output directory and
 * prints "Extracted: &lt;package&gt;" for every written file.
 */
public final class IconExtractor {

    private static final int MIN_ICON_SIZE = 128;

    private IconExtractor() {
    }

    public static void extractAll(Object packageManager, List<?> apps, String outputDir)
            throws Exception {
        File output = new File(outputDir);
        if (!output.exists()) {
            output.mkdirs();
        }

        Class<?> infoClass = AndroidSystem.applicationInfoClass();
        Method loadIcon =
                infoClass.getMethod("loadIcon", Class.forName("android.content.pm.PackageManager"));

        Class<?> bitmapClass = Class.forName("android.graphics.Bitmap");
        Class<?> configClass = Class.forName("android.graphics.Bitmap$Config");
        Object argb8888 = configClass.getField("ARGB_8888").get(null);
        Method createBitmap =
                bitmapClass.getMethod("createBitmap", int.class, int.class, configClass);

        Class<?> canvasClass = Class.forName("android.graphics.Canvas");
        Constructor<?> canvasConstructor = canvasClass.getConstructor(bitmapClass);

        Class<?> drawableClass = Class.forName("android.graphics.drawable.Drawable");
        Method setBounds = drawableClass.getMethod(
                "setBounds", int.class, int.class, int.class, int.class);
        Method draw = drawableClass.getMethod("draw", canvasClass);
        Method getIntrinsicWidth = drawableClass.getMethod("getIntrinsicWidth");
        Method getIntrinsicHeight = drawableClass.getMethod("getIntrinsicHeight");

        Class<?> formatClass = Class.forName("android.graphics.Bitmap$CompressFormat");
        Object pngFormat = formatClass.getField("PNG").get(null);
        Method compress = bitmapClass.getMethod(
                "compress", formatClass, int.class, java.io.OutputStream.class);

        for (Object app : apps) {
            String packageName = AndroidSystem.packageNameOf(app);
            try {
                Object icon = loadIcon.invoke(app, packageManager);
                if (icon == null) {
                    continue;
                }

                int width = Math.max((Integer) getIntrinsicWidth.invoke(icon), MIN_ICON_SIZE);
                int height = Math.max((Integer) getIntrinsicHeight.invoke(icon), MIN_ICON_SIZE);

                Object bitmap = createBitmap.invoke(null, width, height, argb8888);
                Object canvas = canvasConstructor.newInstance(bitmap);

                setBounds.invoke(icon, 0, 0, width, height);
                draw.invoke(icon, canvas);

                File file = new File(output, packageName + ".png");
                try (FileOutputStream out = new FileOutputStream(file)) {
                    compress.invoke(bitmap, pngFormat, 100, out);
                }
                System.out.println("Extracted: " + packageName);
            } catch (Exception e) {
                System.err.println("Failed to extract: " + packageName);
            }
        }
    }
}
