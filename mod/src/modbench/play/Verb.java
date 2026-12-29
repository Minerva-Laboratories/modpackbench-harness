package modbench.play;

/** One action of the agent protocol. */
interface Verb {
    Plan run(Bot bot, Args a);
}
