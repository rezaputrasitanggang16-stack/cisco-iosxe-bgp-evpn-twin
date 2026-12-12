FSM_STATES = ["Idle", "Connect", "Active", "OpenSent", "OpenConfirm", "Established"]


def advance_bgp_state(current_state: str, event: str) -> str:
    if event in {"admin_shutdown", "hold_timer_expired", "notification_rx"}:
        return "Idle"
    if current_state == "Idle" and event == "manual_start":
        return "Connect"
    if current_state == "Connect" and event == "tcp_cr_acked":
        return "OpenSent"
    if current_state == "Connect" and event == "tcp_connection_fails":
        return "Active"
    if current_state == "Active" and event == "tcp_cr_acked":
        return "OpenSent"
    if current_state == "OpenSent" and event == "bgp_open_rx":
        return "OpenConfirm"
    if current_state == "OpenConfirm" and event == "keepalive_rx":
        return "Established"
    return current_state