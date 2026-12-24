FuchsiaCity_MapScripts::
	map_script MAP_SCRIPT_ON_TRANSITION, FuchsiaCity_OnTransition
	.byte 0

FuchsiaCity_OnTransition::
	setworldmapflag FLAG_WORLD_MAP_FUCHSIA_CITY
	call_if_set FLAG_GOT_DOME_FOSSIL, FuchsiaCity_EventScript_SetOmanyteGfx
	call_if_unset FLAG_GOT_DOME_FOSSIL, FuchsiaCity_EventScript_SetKabutoGfx
	end

FuchsiaCity_EventScript_SetOmanyteGfx::
	setvar VAR_OBJ_GFX_ID_0, OBJ_EVENT_GFX_OMANYTE
	return

FuchsiaCity_EventScript_SetKabutoGfx::
	setvar VAR_OBJ_GFX_ID_0, OBJ_EVENT_GFX_KABUTO
	return

FuchsiaCity_EventScript_LittleBoy::
	msgbox FuchsiaCity_Text_DidYouTrySafariGame, MSGBOX_NPC
	end

FuchsiaCity_EventScript_OldMan::
	msgbox FuchsiaCity_Text_SafariZoneZooInFront, MSGBOX_NPC
	end

FuchsiaCity_EventScript_Erik::
	msgbox FuchsiaCity_Text_WheresSara, MSGBOX_NPC
	end

FuchsiaCity_EventScript_Youngster::
	msgbox FuchsiaCity_Text_ItemBallInThere, MSGBOX_NPC
	end

FuchsiaCity_EventScript_Lass::
	lock
	faceplayer
	famechecker FAMECHECKER_KOGA, 3
	msgbox FuchsiaCity_Text_MyFatherIsGymLeader
	release
	end

FuchsiaCity_EventScript_CitySign::
	msgbox FuchsiaCity_Text_CitySign, MSGBOX_SIGN
	end

FuchsiaCity_EventScript_SafariZoneSign::
	msgbox FuchsiaCity_Text_SafariZoneSign, MSGBOX_SIGN
	end

FuchsiaCity_EventScript_SafariGameSign::
	msgbox FuchsiaCity_Text_SafariGameSign, MSGBOX_SIGN
	end

FuchsiaCity_EventScript_WardensHomeSign::
	msgbox FuchsiaCity_Text_WardensHomeSign, MSGBOX_SIGN
	end

@ Unused
FuchsiaCity_EventScript_SafariZoneOfficeSign::
	msgbox FuchsiaCity_Text_SafariZoneOfficeSign, MSGBOX_SIGN
	end

FuchsiaCity_EventScript_GymSign::
	lockall
	famechecker FAMECHECKER_KOGA, 0
	msgbox FuchsiaCity_Text_GymSign
	releaseall
	end

FuchsiaCity_EventScript_ChanseySign::
	lockall
	setvar VAR_0x8004, SPECIES_CHANSEY
	special SetSeenMon
	showmonpic SPECIES_CHANSEY, 10, 3
	msgbox FuchsiaCity_Text_ChanseySign
	hidemonpic
	releaseall
	end

FuchsiaCity_EventScript_VoltorbSign::
	lockall
	setvar VAR_0x8004, SPECIES_VOLTORB
	special SetSeenMon
	showmonpic SPECIES_VOLTORB, 10, 3
	msgbox FuchsiaCity_Text_VoltorbSign
	hidemonpic
	releaseall
	end

FuchsiaCity_EventScript_KangaskhanSign::
	lockall
	setvar VAR_0x8004, SPECIES_KANGASKHAN
	special SetSeenMon
	showmonpic SPECIES_KANGASKHAN, 10, 3
	msgbox FuchsiaCity_Text_KangaskhanSign
	hidemonpic
	releaseall
	end

FuchsiaCity_EventScript_SlowpokeSign::
	lockall
	setvar VAR_0x8004, SPECIES_SLOWPOKE
	special SetSeenMon
	showmonpic SPECIES_SLOWPOKE, 10, 3
	msgbox FuchsiaCity_Text_SlowpokeSign
	hidemonpic
	releaseall
	end

FuchsiaCity_EventScript_LaprasSign::
	lockall
	setvar VAR_0x8004, SPECIES_LAPRAS
	special SetSeenMon
	showmonpic SPECIES_LAPRAS, 10, 3
	msgbox FuchsiaCity_Text_LaprasSign
	hidemonpic
	releaseall
	end

FuchsiaCity_EventScript_FossilMonSign::
	lockall
	goto_if_set FLAG_GOT_DOME_FOSSIL, FuchsiaCity_EventScript_OmanyteSign
	setvar VAR_0x8004, SPECIES_KABUTO
	special SetSeenMon
	showmonpic SPECIES_KABUTO, 10, 3
	msgbox FuchsiaCity_Text_KabutoSign
	hidemonpic
	releaseall
	end

FuchsiaCity_EventScript_OmanyteSign::
	setvar VAR_0x8004, SPECIES_OMANYTE
	special SetSeenMon
	showmonpic SPECIES_OMANYTE, 10, 3
	msgbox FuchsiaCity_Text_OmanyteSign
	hidemonpic
	releaseall
	end

FuchsiaCity_EventScript_GymEntrance::
	goto_if_set FLAG_DEFEATED_KOGA, EventScript_ReleaseEnd
	lock
	applymovement LOCALID_FUCHSIA_GYMKEEPER, FuchsiaCity_Mov_GuardHalt
	applymovement LOCALID_PLAYER, FuchsiaCity_Mov_PlayerStepBack
	checkgympartylimit TRAINER_LEADER_KOGA
	buffernumberstring STR_VAR_1, VAR_0x8001
	msgbox FuchsiaCity_Text_GymGateKeeper_Halt, MSGBOX_DEFAULT
	delay 20
	checkgymlevelcap TRAINER_LEADER_KOGA
	goto_if_eq VAR_RESULT, FALSE, FuchsiaCity_EventScript_GymGateKeeperDenyLevel
	checkgympartylimit TRAINER_LEADER_KOGA
	goto_if_eq VAR_RESULT, TRUE, FuchsiaCity_EventScript_GymGateKeeperAllowEntry
	msgbox FuchsiaCity_Text_GymGateKeeper_Deny, MSGBOX_DEFAULT
FuchsiaCity_EventScript_GymGateKeeperTurnAway::
	applymovement LOCALID_FUCHSIA_GYMKEEPER, FuchsiaCity_Mov_GuardReset
	waitmovement LOCALID_FUCHSIA_GYMKEEPER
	release
	end

FuchsiaCity_EventScript_GymGateKeeperDenyLevel::
	call EventScript_GymLevelCapDeny
	goto FuchsiaCity_EventScript_GymGateKeeperTurnAway

FuchsiaCity_EventScript_GymGateKeeperAllowEntry::
	msgbox FuchsiaCity_Text_GymGateKeeper_Allow, MSGBOX_DEFAULT
	applymovement LOCALID_FUCHSIA_GYMKEEPER, FuchsiaCity_Mov_GuardReset
	waitmovement LOCALID_FUCHSIA_GYMKEEPER
	applymovement LOCALID_PLAYER, FuchsiaCity_Mov_PlayerEnterGym
	waitmovement LOCALID_PLAYER
	release
	end

FuchsiaCity_Mov_GuardHalt:
	face_left
	walk_left
	face_down
	step_end

FuchsiaCity_Mov_PlayerStepBack:
	walk_down
	face_up
	step_end

FuchsiaCity_Mov_GuardReset:
	face_right
	walk_right
	face_down
	step_end

FuchsiaCity_Mov_PlayerEnterGym:
	walk_up
	step_end
