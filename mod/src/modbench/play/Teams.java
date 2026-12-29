package modbench.play;

import com.feed_the_beast.ftblib.lib.data.Universe;
import java.util.Locale;

/**
 * FTB Library. In single player Compact Claustrophobia makes a team at the first join (ftblib.cfg, autocreate_sp), and Team
 * Islands then brings the player to the bedrock hole where the story starts. A dedicated server leaves that to the player,
 * so it is done here with the player's own command.
 */
final class Teams implements Part {
    @Override
    public void join(Bot bot) {
        if (!Rules.PACK.makeTeam || Universe.get().getPlayer(bot.player()).hasTeam()) return;
        bot.command("/team create " + bot.name.toLowerCase(Locale.ROOT));
    }
}
