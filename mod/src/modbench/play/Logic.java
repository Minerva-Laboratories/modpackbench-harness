package modbench.play;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.List;
import java.util.Map;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.util.EnumFacing;
import org.cyclops.cyclopscore.helper.L10NHelpers;
import org.cyclops.cyclopscore.helper.ValueNotifierHelpers;
import org.cyclops.cyclopscore.inventory.IValueNotifiable;
import org.cyclops.cyclopscore.inventory.container.ScrollingInventoryContainer;
import org.cyclops.cyclopscore.inventory.container.button.IButtonClickAcceptor;
import org.cyclops.integrateddynamics.api.evaluate.operator.IOperator;
import org.cyclops.integrateddynamics.api.evaluate.variable.IValueType;
import org.cyclops.integrateddynamics.api.logicprogrammer.ILogicProgrammerElement;
import org.cyclops.integrateddynamics.api.part.aspect.IAspect;
import org.cyclops.integrateddynamics.api.part.aspect.property.IAspectProperties;
import org.cyclops.integrateddynamics.api.part.aspect.property.IAspectPropertyTypeInstance;
import org.cyclops.integrateddynamics.core.evaluate.variable.ValueHelpers;
import org.cyclops.integrateddynamics.core.inventory.container.ContainerAspectSettings;
import org.cyclops.integrateddynamics.core.inventory.container.ContainerMultipartAspects;
import org.cyclops.integrateddynamics.core.inventory.container.ContainerPartSettings;
import org.cyclops.integrateddynamics.core.logicprogrammer.OperatorLPElement;
import org.cyclops.integrateddynamics.core.logicprogrammer.ValueTypeStringLPElement;
import org.cyclops.integrateddynamics.inventory.container.ContainerLogicProgrammerBase;
import org.cyclops.integrateddynamics.inventory.container.ContainerPartReader;

/**
 * The windows of Integrated Dynamics and its family: the parts of a cable, their settings, and the logic programmer. The
 * verbs do what the handlers of ButtonClickPacket, ValueNotifyPacket and the LogicProgrammer packets do.
 */
final class Logic implements Part {
    private static final int MOST_LISTED = 80;

    private static final int LONGEST_VALUE = 1024;
    private static final int LONGEST_LABEL = 64;

    @Override
    public void register(Map<String, Verb> verbs) {
        verbs.put("logic", (bot, a) -> Plan.now(read(bot, a)));
        verbs.put("logic_program", Logic::program);
        verbs.put("logic_settings", Logic::settings);
        verbs.put("logic_set", Logic::set);
    }

    // --- Reading -----------------------------------------------------------------------------------------

    private static Container window(Bot bot) {
        Container c = bot.player().field_71070_bA;
        if (c instanceof ContainerMultipartAspects || c instanceof ContainerPartSettings || c instanceof ContainerAspectSettings
                || c instanceof ContainerLogicProgrammerBase) return c;
        throw new Refused("open a part on a cable or a logic programmer first");
    }

    @SuppressWarnings("unchecked")
    private static List<Object> items(ScrollingInventoryContainer<?> c) {
        try {
            Method m = ScrollingInventoryContainer.class.getDeclaredMethod("getUnfilteredItems");
            m.setAccessible(true);
            return (List<Object>) m.invoke(c);
        } catch (NoSuchMethodException | IllegalAccessException | InvocationTargetException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String name(String key) {
        return L10NHelpers.localize(key);
    }

    private static String type(IValueType<?> t) {
        return name(t.getTranslationKey());
    }

    private static JsonObject read(Bot bot, Args a) {
        Container c = window(bot);
        if (c instanceof ContainerLogicProgrammerBase) return programmer((ContainerLogicProgrammerBase) c, a.text("search", "").toLowerCase());
        JsonObject o = new JsonObject();
        if (c instanceof ContainerPartSettings) {
            ContainerPartSettings p = (ContainerPartSettings) c;
            o.addProperty("update_ticks", p.getLastUpdateValue());
            o.addProperty("priority", p.getLastPriorityValue());
            o.addProperty("channel", p.getLastChannelValue());
            o.addProperty("side", p.getLastSideValue() < 0 ? "default" : EnumFacing.values()[p.getLastSideValue()].func_176610_l());
        } else if (c instanceof ContainerAspectSettings) {
            ContainerAspectSettings p = (ContainerAspectSettings) c;
            p.getPropertyIds().forEach((id, property) -> o.addProperty(key(property.getTranslationKey()), type(property.getType()) + ": "
                    + ValueHelpers.serializeRaw(p.getPropertyValue(property))));
        } else {
            aspects((ContainerMultipartAspects<?, ?, ?>) c, o);
        }
        return o;
    }

    /** The last useful word of a translation key, such as "channel" of "aspect...properties.integratedtunnels.channel.name". */
    private static String key(String translation) {
        String[] parts = translation.replaceAll("\\.name$", "").split("\\.");
        return parts[parts.length - 1];
    }

    private static void aspects(ContainerMultipartAspects<?, ?, ?> c, JsonObject o) {
        JsonArray list = new JsonArray();
        List<Object> all = items(c);
        for (int i = 0; i < all.size(); i++) {
            IAspect<?, ?> aspect = (IAspect<?, ?>) all.get(i);
            JsonObject x = new JsonObject();
            x.addProperty("aspect", name(aspect.getTranslationKey()));
            x.addProperty("type", type(aspect.getValueType()));
            for (Slot s : c.field_75151_b) {
                if (s.getSlotIndex() != i) continue;
                if (s.field_75224_c == c.getInputSlots()) x.addProperty("card_slot", s.field_75222_d);
                else if (s.field_75224_c != c.getPlayer().field_71071_by) x.addProperty("output_slot", s.field_75222_d);
            }
            if (c instanceof ContainerPartReader) x.addProperty("value", value((ContainerPartReader<?, ?>) c, aspect));
            if (aspect.hasProperties()) x.addProperty("settings", true);
            list.add(x);
        }
        o.addProperty("part", name(c.getPartType().getTranslationKey()));
        o.add("aspects", list);
        if (c instanceof org.cyclops.integrateddynamics.inventory.container.ContainerPartWriter) {
            o.addProperty("value", ((org.cyclops.integrateddynamics.inventory.container.ContainerPartWriter<?, ?>) c).getWriteValue());
        }
    }

    private static String value(ContainerPartReader<?, ?> c, IAspect<?, ?> aspect) {
        org.apache.commons.lang3.tuple.Pair<String, Integer> p = c.getReadValue(
                (org.cyclops.integrateddynamics.api.part.aspect.IAspectRead<?, ?>) aspect);
        return p == null ? null : p.getLeft();
    }

    // --- Settings of a part ------------------------------------------------------------------------------

    /** The gear button of a part's window, or the small button beside one aspect. */
    private static Plan settings(Bot bot, Args a) {
        Container c = window(bot);
        if (!(c instanceof ContainerMultipartAspects)) throw new Refused("this window has no settings button");
        int button = ContainerPartSettings.BUTTON_SETTINGS;
        if (a.has("aspect")) {
            button = -1;
            for (Object x : items((ContainerMultipartAspects<?, ?, ?>) c)) {
                IAspect<?, ?> aspect = (IAspect<?, ?>) x;
                if (!name(aspect.getTranslationKey()).equalsIgnoreCase(a.text("aspect"))) continue;
                Integer id = ((ContainerMultipartAspects<?, ?, ?>) c).getAspectPropertyButtons().get(aspect);
                if (id == null) throw new Refused("this aspect has no settings");
                button = id;
            }
            if (button < 0) throw new Refused("no aspect of that name; see logic()");
        }
        int press = button;
        return new Plan().run(() -> ((IButtonClickAcceptor<?>) window(bot)).onButtonClick(press)).ticks(2).end(o -> {
            if (bot.player().field_71070_bA == c) throw new Refused("the button opened nothing");
            read(bot, new Args(new JsonObject())).entrySet().forEach(e -> o.add(e.getKey(), e.getValue()));
        });
    }

    private static Plan set(Bot bot, Args a) {
        Container c = window(bot);
        String setting = a.text("setting");
        NBTTagCompound tag = new NBTTagCompound();
        int id = -1;
        if (c instanceof ContainerPartSettings) {
            ContainerPartSettings p = (ContainerPartSettings) c;
            int value;
            switch (setting) {
                case "update_ticks":
                    id = p.getLastUpdateValueId();
                    value = a.integer("value", 1, 100000);
                    break;
                case "priority":
                    id = p.getLastPriorityValueId();
                    value = a.integer("value");
                    break;
                case "channel":
                    id = p.getLastChannelValueId();
                    value = a.integer("value");
                    break;
                case "side":
                    id = p.getLastSideValueId();
                    EnumFacing f = EnumFacing.func_176739_a(a.text("value"));
                    if (f == null && !a.text("value").equals("default")) throw new Refused("side must be default or a direction");
                    value = f == null ? -1 : f.ordinal();
                    break;
                default:
                    throw new Refused("setting must be update_ticks, priority, channel or side");
            }
            tag.func_74768_a(ValueNotifierHelpers.KEY, value);
        } else if (c instanceof ContainerAspectSettings) {
            for (Map.Entry<Integer, IAspectPropertyTypeInstance> e : ((ContainerAspectSettings) c).getPropertyIds().entrySet()) {
                if (!key(e.getValue().getTranslationKey()).equals(setting)) continue;
                id = e.getKey();
                check(e.getValue(), a.text("value"));
            }
            if (id < 0) throw new Refused("no such setting; see logic()");
            tag.func_74778_a(ValueNotifierHelpers.KEY, a.text("value"));
        } else {
            throw new Refused("open the settings first with logic_settings");
        }
        int which = id;
        return new Plan().run(() -> ((IValueNotifiable) window(bot)).onUpdate(which, tag)).ticks(2)
                .end(o -> read(bot, new Args(new JsonObject())).entrySet().forEach(e -> o.add(e.getKey(), e.getValue())));
    }

    /** The field of the window turns red and sends nothing when the text is no value of the type. */
    @SuppressWarnings("unchecked")
    private static void check(IAspectPropertyTypeInstance property, String raw) {
        try {
            if (property.getValidator().test(ValueHelpers.deserializeRaw(property.getType(), raw))) return;
        } catch (RuntimeException e) {
            // Not readable as this type.
        }
        throw new Refused("that is not a valid " + type(property.getType()));
    }

    // --- Logic programmer --------------------------------------------------------------------------------

    private static String id(ILogicProgrammerElement e) {
        return e.getType().getName(e);
    }

    private static JsonObject programmer(ContainerLogicProgrammerBase c, String search) {
        JsonObject o = new JsonObject();
        JsonArray list = new JsonArray();
        int more = 0;
        for (Object x : items(c)) {
            ILogicProgrammerElement e = (ILogicProgrammerElement) x;
            JsonObject j = new JsonObject();
            j.addProperty("element", id(e));
            if (e instanceof OperatorLPElement) {
                IOperator op = ((OperatorLPElement) e).getOperator();
                StringBuilder in = new StringBuilder();
                for (IValueType<?> t : op.getInputTypes()) in.append(in.length() > 0 ? ", " : "").append(type(t));
                j.addProperty("operator", op.getLocalizedNameFull());
                j.addProperty("types", in + " -> " + type(op.getOutputType()));
            }
            if (!search.isEmpty() && !j.toString().toLowerCase().contains(search)) continue;
            if (list.size() < MOST_LISTED) list.add(j);
            else more++;
        }
        o.add("elements", list);
        if (more > 0) o.addProperty("more", more + "; use search");
        active(c, o);
        return o;
    }

    private static void active(ContainerLogicProgrammerBase c, JsonObject o) {
        if (c.getActiveElement() == null) return;
        o.addProperty("active", id(c.getActiveElement()));
        JsonArray slots = new JsonArray();
        for (Slot s : c.field_75151_b) if (s.field_75224_c == c.getTemporaryInputSlots()) slots.add(s.field_75222_d);
        o.add("input_slots", slots);
        o.addProperty("write_slot", c.field_75151_b.get(0).field_75222_d);
        L10NHelpers.UnlocalizedString error = c.getActiveElement().validate();
        if (error != null) o.addProperty("problem", error.localize());
    }

    /** Choose an element on the left, fill in its field, and name the card. */
    private static Plan program(Bot bot, Args a) {
        Container w = window(bot);
        if (!(w instanceof ContainerLogicProgrammerBase)) throw new Refused("open a logic programmer first");
        ContainerLogicProgrammerBase c = (ContainerLogicProgrammerBase) w;
        Plan plan = new Plan();
        if (a.has("element")) {
            ILogicProgrammerElement chosen = null;
            for (Object x : items(c)) if (id((ILogicProgrammerElement) x).equals(a.text("element"))) chosen = (ILogicProgrammerElement) x;
            if (chosen == null) throw new Refused("no such element; see logic(search=...)");
            String type = chosen.getType().getName();
            String id = id(chosen);
            plan.run(() -> {
                if (c.getActiveElement() == null || !id(c.getActiveElement()).equals(id)) c.setActiveElementById(type, id);
            }).ticks(2);
        }
        if (a.has("value")) {
            String value = a.text("value");
            if (value.length() > LONGEST_VALUE) throw new Refused("the field takes at most " + LONGEST_VALUE + " characters");
            plan.run(() -> {
                if (!(c.getActiveElement() instanceof ValueTypeStringLPElement)) throw new Refused("this element has no text field");
                ((ValueTypeStringLPElement) c.getActiveElement()).getInnerGuiElement().setInputString(value);
                c.onDirty();
            }).ticks(2);
        }
        if (a.has("label") && a.text("label").length() > LONGEST_LABEL) throw new Refused("a label has at most " + LONGEST_LABEL + " characters");
        if (a.has("label")) plan.run(() -> c.onLabelPacket(a.text("label"))).ticks(2);
        return plan.ticks(1).end(o -> active(c, o));
    }
}
