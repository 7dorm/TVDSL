import java.util.Arrays;

public final class ImmutableIntArray {
    private final int[] data;

    private ImmutableIntArray(int[] owned) { data = owned; }

    public static ImmutableIntArray copyOf(int[] src) {
        return new ImmutableIntArray(src.clone());
    }

    public static ImmutableIntArray of(int... elems) { return copyOf(elems); }

    public int length() { return data.length; }

    public int get(int index) { return data[index]; }

    public ImmutableIntArray with(int index, int value) {
        int[] updated = data.clone();
        updated[index] = value;
        return new ImmutableIntArray(updated);
    }

    @Override public String toString() { return Arrays.toString(data); }
}
