# Released under the MIT License. See LICENSE for details.

from datetime import datetime

import setting
from chathandle.chatfilter import chatfilter
from chathandle.chatcommands import command_executor
from features import votingmachine
from playersdata import pdata
from serverdata import serverdata

import bascenev1 as bs
from tools import logger, servercheck

settings = setting.get_settings_data()


def filter_chat_message(msg, client_id):
    now = datetime.now()
    # bypassing chat filter for host
    if client_id == -1:
        if msg.startswith("/"):
            command_executor.execute(msg, client_id)
            return None 
        logger.log(f"Host msg: | {msg}", "chat")
        return msg
    acid = ""
    displaystring = ""
    currentname = ""

    for i in bs.get_game_roster():
        if i['client_id'] == client_id:
            acid = i['account_id']
            try:
                currentname = i['players'][0]['name_full']
            except:
                currentname = "<in-lobby>"
            displaystring = i['display_string']
    if acid:
        msg = chatfilter.filter(msg, acid, client_id)
    else:
        bs.broadcastmessage("Fetching your account info , please wait",
                            transient=True, clients=[client_id])
        return

    if msg == None:
        return
    logger.log(f'{acid}  |  {displaystring}| {currentname} | {msg}', "chat")
    if msg.startswith("/"):
        msg = command_executor.execute(msg, client_id)
        if msg == None:
            return

    if msg in ["end", "dv", "nv", "sm"] and settings.get("allow_votes", True):
        votingmachine.vote(acid, client_id, msg)

    if acid in serverdata.clients and serverdata.clients[acid]["verified"]:

        if serverdata.muted:
            bs.broadcastmessage("Server on mute",
                                transient=True, clients=[client_id])
            return

        elif acid in pdata.get_blacklist()[
                "muted-ids"] and now < datetime.strptime(
                pdata.get_blacklist()["muted-ids"][acid]["till"],
                "%Y-%m-%d %H:%M:%S"):
            bs.broadcastmessage(
                "You are on mute, maybe try after some time", transient=True,
                clients=[client_id])
            return None
        elif servercheck.get_account_age(
                serverdata.clients[acid]["accountAge"]) < settings.get(
                'min_age_to_chat_in_hours', 78):
            bs.broadcastmessage("New accounts not allowed to chat here",
                                transient=True, clients=[client_id])
            return None
        else:
            if msg.startswith(",") and settings.get("allow_team_chat", True):
                return command_executor.QuickAccess(msg, client_id)
            if msg.startswith(".") and settings.get("allow_in_game_chat", True):
                return command_executor.QuickAccess(msg, client_id)
            try:
                from tools.local_mute import check_personal_mute_and_send
                sender_name = (
                    currentname
                    if currentname and currentname != "<in-lobby>"
                    else displaystring
                ) or f"Client {client_id}"
                return check_personal_mute_and_send(
                    msg, client_id, acid, sender_name
                )
            except Exception as e:
                print(f"Error checking personal mute: {e}")
                return msg

    else:
        bs.broadcastmessage("Fetching your account info , Wait a minute",
                            transient=True, clients=[client_id])
        return None
