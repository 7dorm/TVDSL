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

ltl no_error { [] (state != error) }

ltl ack_origin { [] ((state == ack) -> (previous == req)) }

ltl idle_origin {
    [] ((state == idle) -> ((previous == idle) || (previous == ack)))
}

ltl response { [] ((state == req) -> <> (state == ack)) }

ltl recurrent_ack { [] <> (state == ack) }
