package modbench.play.adapters;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import li.cil.oc.common.container.ComponentSlot;
import li.cil.oc.common.template.AssemblerTemplates;
import li.cil.oc.common.tileentity.Assembler;
import li.cil.oc.common.tileentity.Charger;
import li.cil.oc.common.tileentity.traits.Computer;
import modbench.play.Refused;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Slot;
import net.minecraft.util.text.ITextComponent;

/** OpenComputers: the assemble button, the power button and what the windows of those blocks say. */
public final class ComputerAdapter implements Adapter {
    @Override
    public boolean handles(EntityPlayerMP player, Target t) {
        return t.tile instanceof Assembler || t.tile instanceof Computer || t.tile instanceof Charger;
    }

    @Override
    public JsonObject describe(EntityPlayerMP player, Target t) {
        JsonObject o = new JsonObject();
        JsonObject settings = new JsonObject();
        if (t.tile instanceof Assembler) {
            Assembler a = (Assembler) t.tile;
            settings.addProperty("assemble", "true starts the assembly");
            o.addProperty("ready", a.canAssemble());
            message(a, o);
            if (a.isAssembling()) {
                o.addProperty("progress_percent", (int) a.progress());
                o.addProperty("seconds_left", a.timeRemaining());
            }
        } else if (t.tile instanceof Charger) {
            Charger c = (Charger) t.tile;
            o.addProperty("charge_speed", Math.round(c.chargeSpeed() * 100) + "%");
        } else {
            li.cil.oc.api.machine.Machine m = ((Computer) t.tile).machine();
            if (m == null) return o;
            settings.addProperty("power", (m.isRunning() ? "on" : "off") + "; on or off");
            o.addProperty("components", m.componentCount() + " of " + m.maxComponents());
            if (m.lastError() != null) o.addProperty("last_error", m.lastError());
            if (t.tile instanceof li.cil.oc.common.tileentity.RobotProxy) {
                li.cil.oc.common.tileentity.Robot r = ((li.cil.oc.common.tileentity.RobotProxy) t.tile).robot();
                o.addProperty("energy", Math.round(r.globalBuffer()) + " of " + Math.round(r.globalBufferSize()));
                o.addProperty("name", r.name());
            }
        }
        o.add("settings", settings);
        return o;
    }

    /** The lines below the progress bar and the tooltip of the button. */
    private static void message(Assembler a, JsonObject o) {
        scala.Option<?> template = AssemblerTemplates.select(a.func_70301_a(0));
        if (template.isEmpty()) return;
        try {
            for (Method m : template.get().getClass().getMethods()) {
                if (!m.getName().equals("validate")) continue;
                scala.Tuple3<?, ?, ?> r = (scala.Tuple3<?, ?, ?>) m.invoke(template.get(), a);
                if (r._2() != null) o.addProperty("message", ((ITextComponent) r._2()).func_150260_c());
                JsonArray warnings = new JsonArray();
                for (ITextComponent w : (ITextComponent[]) r._3()) warnings.add(w.func_150260_c());
                if (warnings.size() > 0) o.add("warnings", warnings);
            }
        } catch (IllegalAccessException | InvocationTargetException e) {
            throw new IllegalStateException(e);
        }
    }

    @Override
    public void set(EntityPlayerMP player, Target t, String setting, JsonElement value) {
        if (t.tile instanceof Assembler && setting.equals("assemble")) {
            Assembler a = (Assembler) t.tile;
            if (a.isAssembling()) throw new Refused("it is already assembling");
            // PacketHandler.onRobotAssemblerStart
            if (!a.start(false)) throw new Refused("the assemble button is not lit; inspect says why");
        } else if (t.tile instanceof Computer && setting.equals("power")) {
            String v = value.getAsString();
            if (!v.equals("on") && !v.equals("off")) throw new Refused("power must be on or off");
            power(((Computer) t.tile).machine(), v.equals("on"), player);
        } else {
            throw new Refused("no such setting here: " + setting);
        }
    }

    /** The power button of a window (PacketHandler.onComputerPower). */
    private static void power(li.cil.oc.api.machine.Machine machine, boolean on, EntityPlayerMP player) {
        Object handler = li.cil.oc.server.PacketHandler$.MODULE$;
        for (Method m : handler.getClass().getDeclaredMethods()) {
            if (!m.getName().equals("trySetComputerPower")) continue;
            m.setAccessible(true);
            try {
                m.invoke(handler, machine, on, player);
                return;
            } catch (IllegalAccessException | InvocationTargetException e) {
                throw new IllegalStateException(e);
            }
        }
        throw new IllegalStateException("no power handler");
    }

    /** What the picture on a slot of an OpenComputers window says, or null. */
    public static String accepts(Slot s) {
        if (!(s instanceof ComponentSlot)) return null;
        ComponentSlot c = (ComponentSlot) s;
        if (c.slot() == null || c.slot().equals("none") || c.slot().isEmpty()) return "closed";
        return c.slot() + (c.tier() >= 0 && c.tier() < 4 ? " up to tier " + (c.tier() + 1) : "");
    }
}
