# Released under the MIT License. See LICENSE for details.
import _thread
import time

import setting
from features import profanity
from playersdata import pdata
from serverdata import serverdata

import bascenev1 as bs
from tools import logger
from tools import servercheck

settings = setting.get_settings_data()


def check_permissions(accountid):
    roles = pdata.get_roles()
    for role in roles:
        if accountid in roles[role]["ids"] and (
                role == "bypass-warn" or role == "owner"):
            return True
    return False


def filter(msg, pb_id, client_id):
    new_msg = profanity.censor(msg)
    if new_msg != msg:
        bs.broadcastmessage("Don\'t ABUSE!", color=(1, 0, 0), transient=True,
                            clients=[client_id])
        if not check_permissions(pb_id):
            addWarn(pb_id, client_id)
        else:
            bs.broadcastmessage("Special role found, Warn BYPASSED!",
                                color=(0, 1, 0), transient=True,
                                clients=[client_id])

    now = time.time()
    if pb_id not in serverdata.clients:
        return None

    if "lastMsgTime" in serverdata.clients[pb_id]:
        count = serverdata.clients[pb_id]["cMsgCount"]
        smsgcount = serverdata.clients[pb_id]['cSameMsg']
        if now - serverdata.clients[pb_id]["lastMsgTime"] < 8:
            count += 1
            if count == 2:  # when 3 msgs
                bs.broadcastmessage("Sending messages too fast, cool down...",
                                    color=(1, 0.40, 0.50), transient=True,
                                    clients=[client_id])
            elif count >= 3:  # when 4 msgs
                bs.broadcastmessage("Don\'t SPAM!", color=(1, 0, 0),
                                    transient=True, clients=[client_id])
                if not check_permissions(pb_id):
                    addWarn(pb_id, client_id)
                else:
                    bs.broadcastmessage("Special role found, Warn BYPASSED!",
                                        color=(0, 1, 0), transient=True,
                                        clients=[client_id])
                count = 0
        elif now - serverdata.clients[pb_id]["lastMsgTime"] < 20:
            # < 30
            if serverdata.clients[pb_id]["lastMsg"] == msg:
                if len(msg) > 5:
                    smsgcount += 1
                    if smsgcount >= 3:
                        logger.log(pb_id + " | kicked for chat spam")
                        bs.disconnect_client(client_id)
                        smsgcount = 0
                bs.broadcastmessage("Don\'t SPAM!", color=(1, 0, 0),
                                    transient=True, clients=[client_id])
                if not check_permissions(pb_id):
                    addWarn(pb_id, client_id)
                else:
                    bs.broadcastmessage("Special role found, Warn BYPASSED!",
                                        color=(0, 1, 0), transient=True,
                                        clients=[client_id])
            else:
                smsgcount = 0
        else:
            count = 0
            smsgcount = 0

        serverdata.clients[pb_id]['cMsgCount'] = count
        serverdata.clients[pb_id]['lastMsgTime'] = now
        serverdata.clients[pb_id]['lastMsg'] = msg
        serverdata.clients[pb_id]['cSameMsg'] = smsgcount
    else:
        serverdata.clients[pb_id]['cMsgCount'] = 0
        serverdata.clients[pb_id]['lastMsgTime'] = now
        serverdata.clients[pb_id]['lastMsg'] = msg
        serverdata.clients[pb_id]['cSameMsg'] = 0
    return new_msg


def addWarn(pb_id, client_id):
    now = time.time()
    player = serverdata.clients[pb_id]
    warn = player['warnCount']
    cooldown = settings.get("warn_cooldown_minutes", 30) * 60
    max_warns = settings.get("max_warn_count", 2)
    after_kick_msg = settings.get("after_warn_kick_msg", "Enough warnings, Goodbye have a nice day :)")
    warn_prefix = settings.get("warn_msg", "WARNING !!!")

    if now - player['lastWarned'] <= cooldown:
        warn += 1
        if warn > max_warns:
            bs.broadcastmessage(after_kick_msg, color=(1, 0, 0),
                                transient=True, clients=[client_id])
            logger.log(pb_id + " | kicked for chat spam")
            bs.disconnect_client(client_id)
            _thread.start_new_thread(servercheck.report_spam, (pb_id,))

        else:
            bs.broadcastmessage(
                warn_prefix + f"\n\nWarn Count = {warn}/3!!!",
                color=(1, 0, 0), transient=True, clients=[client_id])
    else:
        warn = 0
    serverdata.clients[pb_id]["warnCount"] = warn
    serverdata.clients[pb_id]['lastWarned'] = now
