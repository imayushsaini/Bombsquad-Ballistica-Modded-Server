from random import randint

import setting
from spazmod import tag
import babase
import bascenev1 as bs

_setting = setting.get_settings_data()

if _setting.get('enable_effects', True):
    from spazmod import spaz_effects

    spaz_effects.apply()


def update_name():
    from stats import mystats
    stat = mystats.get_all_stats()
    ros = bs.get_game_roster()
    for i in ros:
        if i['account_id']:
            name = i['display_string']
            aid = i['account_id']
            if aid in stat:
                stat[aid]['name'] = name
    mystats.dump_stats(stat)


# all activites related to modify spaz by any how will be here


def main(spaz, node, player):
    if _setting.get('enable_hp_tag', True):
        tag.addhp(node, spaz)
    if _setting.get('enable_tags', True):
        tag.addtag(node, player)
    if _setting.get('enable_rank', True):
        tag.addrank(node, player)
    if _setting.get('enable_ping', True):
        tag.addping(node, player)
    pmod = _setting.get("player_mod", {})
    if pmod.get('default_boxing_gloves', True):
        spaz.equip_boxing_gloves()
    if pmod.get('default_shield', False):
        spaz.equip_shields()
    spaz.bomb_type = pmod.get('default_bomb', 'normal')
    spaz.bomb_count = pmod.get('default_bomb_count', 1)
    # update_name()  will add threading here later . it was adding delay on game start


def getCharacter(player, character):
    if _setting.get("same_character_for_team", False):

        if "character" in player.team.sessionteam.customdata:
            return player.team.sessionteam.customdata["character"]

    return character


def getRandomCharacter(otherthen):
    characters = list(babase.app.classic.spaz_appearances.keys())
    invalid_characters = ["Snake Shadow", "Lee", "Zola", "Butch", "Witch",
                          "Middle-Man", "Alien", "OldLady", "Wrestler",
                          "Gretel", "Robot"]

    while True:
        val = randint(0, len(characters) - 1)
        ch = characters[val]
        if ch not in invalid_characters and ch not in otherthen:
            return ch


def setTeamCharacter():
    if not _setting.get("same_character_for_team", False):
        return
    used = []
    teams = bs.get_foreground_host_session().sessionteams
    if len(teams) < 10:
        for team in teams:
            character = getRandomCharacter(used)
            used.append(character)
            team.name = character
            team.customdata["character"] = character
