import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.util.Arrays;

public final class FunnyLauncher {
    private FunnyLauncher() {}

    static int divide(int left, int right) { return left / right; }

    private static Object argument(Class<?> type, String value) {
        if (type == int.class) return Integer.parseInt(value);
        if (type != ImmutableIntArray.class || !value.startsWith("[") || !value.endsWith("]"))
            throw new IllegalArgumentException("Expected an int array, got " + value);
        String body = value.substring(1, value.length() - 1);
        return ImmutableIntArray.copyOf(body.isEmpty() ? new int[0] :
            Arrays.stream(body.split(",")).mapToInt(Integer::parseInt).toArray());
    }

    public static void main(String[] args) throws Throwable {
        Class<?> module = Class.forName("FunnyModule");
        for (Method method : module.getDeclaredMethods()) {
            if (!Modifier.isPublic(method.getModifiers()) || !Modifier.isStatic(method.getModifiers())
                    || !method.getName().equals(args[0])) continue;
            Class<?>[] types = method.getParameterTypes();
            if (types.length != args.length - 1)
                throw new IllegalArgumentException("Expected " + types.length + " arguments");
            Object[] inputs = new Object[types.length];
            for (int i = 0; i < inputs.length; ++i) inputs[i] = argument(types[i], args[i + 1]);
            Object result;
            try {
                result = method.invoke(null, inputs);
            } catch (InvocationTargetException error) {
                throw error.getCause();
            }
            if (result instanceof int[]) System.out.println(Arrays.toString((int[]) result));
            else if (result instanceof Object[]) System.out.println(Arrays.deepToString((Object[]) result));
            else System.out.println(result);
            return;
        }
        throw new IllegalArgumentException("Unknown Funny function: " + args[0]);
    }
}
