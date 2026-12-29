package benchfilm;

import java.lang.reflect.Field;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Proxy;
import net.minecraftforge.fml.common.FMLCommonHandler;
import net.minecraftforge.fml.common.IFMLSidedHandler;

/**
 * Forge makes the search lists of the creative menu and the recipe book anew each time a recording is opened and closed, because the numbers of
 * the items could have changed. With a large pack this takes four to five seconds each time, and nobody searches for anything here.
 */
final class NoSearch {
    private static IFMLSidedHandler own;

    private NoSearch() {
    }

    static void on() throws ReflectiveOperationException {
        if (own != null) {
            return;
        }
        Field field = field();
        IFMLSidedHandler real = (IFMLSidedHandler) field.get(FMLCommonHandler.instance());
        field.set(FMLCommonHandler.instance(), Proxy.newProxyInstance(NoSearch.class.getClassLoader(), new Class<?>[] {IFMLSidedHandler.class},
            (proxy, method, arguments) -> {
                if (method.getName().equals("reloadSearchTrees")) {
                    return null;
                }
                try {
                    return method.invoke(real, arguments);
                } catch (InvocationTargetException e) {
                    throw e.getCause();
                }
            }));
        own = real;
    }

    static void off() throws ReflectiveOperationException {
        if (own != null) {
            field().set(FMLCommonHandler.instance(), own);
            own = null;
        }
    }

    private static Field field() throws NoSuchFieldException {
        Field field = FMLCommonHandler.class.getDeclaredField("sidedDelegate");
        field.setAccessible(true);
        return field;
    }
}
