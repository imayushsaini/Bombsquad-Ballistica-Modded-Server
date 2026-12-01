import random

import setting

import bascenev1 as bs

setti = setting.get_settings_data()


def showScoreScreenAnnouncement():
    cfg = setti.get("score_screen_announcement", {})
    if cfg.get("enable", True):
        color = ((0 + random.random() * 1.0), (0 + random.random() * 1.0),
                 (0 + random.random() * 1.0))
        msgs = cfg.get("msg", [])
        if msgs:
            bs.broadcastmessage(random.choice(msgs), color=color)
