package modbench.play;

/** A rule or the game refused the action. The message goes to the agent, so it says only what a player could know. */
public class Refused extends RuntimeException {
    public Refused(String message) {
        super(message, null, false, false);
    }
}
