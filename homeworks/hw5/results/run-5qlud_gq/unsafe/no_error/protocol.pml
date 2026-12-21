/* P09 request/response graph. Each d_step is one graph edge.
 * REPAIRED removes req -> req; UNSAFE adds req -> error.
 * previous is an observer, never used to enable/disable an edge.
 */
mtype = { idle, req, ack, error };
mtype state = idle;
mtype previous = idle;

active proctype Protocol()
{
    do
    :: d_step { state == idle; previous = state; state = req }
#ifndef REPAIRED
    :: d_step { state == req; previous = state; state = req }
#endif
    :: d_step { state == req; previous = state; state = ack }
    :: d_step { state == ack; previous = state; state = idle }
#ifdef UNSAFE
    :: d_step { state == req; previous = state; state = error }
#endif
    :: d_step { state == error; previous = state; state = error }
    od
}

/* Safety: error is unreachable. */
ltl no_error { [] (state != error) }
/* Safety: an acknowledgement can only be produced after a request. */
ltl ack_origin { [] ((state == ack) -> (previous == req)) }
/* Safety: returning to idle requires ack; idle/idle is the initial state. */
ltl idle_origin {
    [] ((state == idle) -> ((previous == idle) || (previous == ack)))
}
/* Liveness: every request is eventually acknowledged. */
ltl response { [] ((state == req) -> <> (state == ack)) }
/* Liveness: acknowledgements occur infinitely often. */
ltl recurrent_ack { [] <> (state == ack) }
