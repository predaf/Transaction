from app.watchdog import ErrorWatchdog

class L:
    def warn(self,*a,**k): pass
    def info(self,*a,**k): pass

def test_watchdog_pause():
    cfg={"watchdog":{"enabled":True,"max_consecutive_errors":2,"pause_sec":1,"backoff_factor":2.0,"max_pause_sec":10}}
    wd=ErrorWatchdog(cfg,L())
    class E(Exception): pass
    # emulate watchworthy by monkeypatching instance method (simplified)
    wd._watchworthy=lambda e: True
    wd.record_error(E("x"))
    assert not wd.is_paused()
    wd.record_error(E("y"))
    assert wd.is_paused()
