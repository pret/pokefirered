SaffronCity_MapScripts::
	map_script MAP_SCRIPT_ON_TRANSITION, SaffronCity_OnTransition
	.byte 0

SaffronCity_OnTransition::
	setworldmapflag FLAG_WORLD_MAP_SAFFRON_CITY
	call_if_unset FLAG_RESCUED_MR_FUJI, SaffronCity_EventScript_MoveDoorGuardGrunt
	end

SaffronCity_EventScript_MoveDoorGuardGrunt::
	setobjectxyperm LOCALID_SAFFRON_DOOR_GUARD_GRUNT, 33, 31
	return

SaffronCity_EventScript_RocketGrunt1::
	msgbox SaffronCity_Text_WhatDoYouWantGetLost, MSGBOX_NPC
	end

SaffronCity_EventScript_RocketGrunt2::
	msgbox SaffronCity_Text_BossTakeTownForTeamRocket, MSGBOX_NPC
	end

SaffronCity_EventScript_RocketGrunt3::
	msgbox SaffronCity_Text_DontGetDefiantOrIllHurtYou, MSGBOX_NPC
	end

SaffronCity_EventScript_RocketGrunt4::
	msgbox SaffronCity_Text_SaffronBelongsToTeamRocket, MSGBOX_NPC
	end

SaffronCity_EventScript_RocketGrunt5::
	msgbox SaffronCity_Text_CriminalLifeMakesMeFeelAlive, MSGBOX_NPC
	end

SaffronCity_EventScript_RocketGrunt6::
	msgbox SaffronCity_Text_WatchWhereYoureWalking, MSGBOX_NPC
	end

SaffronCity_EventScript_RocketGrunt7::
	msgbox SaffronCity_Text_WeCanExploitMonsAroundWorld, MSGBOX_NPC
	end

SaffronCity_EventScript_DoorGuardGrunt::
	lock
	goto_if_set FLAG_RESCUED_MR_FUJI, SaffronCity_EventScript_DoorGuardAsleep
	applymovement LOCALID_SAFFRON_DOOR_GUARD_GRUNT, Common_Movement_FacePlayer
	waitmovement 0
	msgbox SaffronCity_Text_ImASecurityGuard
	release
	end

SaffronCity_EventScript_DoorGuardAsleep::
	textcolor NPC_TEXT_COLOR_NEUTRAL
	msgbox SaffronCity_Text_HesTakingASnooze
	release
	end

SaffronCity_EventScript_WorkerM::
	msgbox SaffronCity_Text_YouBeatTeamRocket, MSGBOX_NPC
	end

SaffronCity_EventScript_Youngster::
	msgbox SaffronCity_Text_SafeToGoOutAgain, MSGBOX_NPC
	end

SaffronCity_EventScript_Lass::
	msgbox SaffronCity_Text_PeopleComingBackToSaffron, MSGBOX_NPC
	end

SaffronCity_EventScript_Boy::
	msgbox SaffronCity_Text_FlewHereOnPidgeot, MSGBOX_NPC
	end

SaffronCity_EventScript_Pidgeot::
	lock
	faceplayer
	waitse
	playmoncry SPECIES_PIDGEOT, CRY_MODE_NORMAL
	msgbox SaffronCity_Text_Pidgeot
	waitmoncry
	release
	end

SaffronCity_EventScript_Man::
	msgbox SaffronCity_Text_SawRocketBossEscaping, MSGBOX_NPC
	end

SaffronCity_EventScript_CitySign::
	msgbox SaffronCity_Text_CitySign, MSGBOX_SIGN
	end

SaffronCity_EventScript_DojoSign::
	msgbox SaffronCity_Text_FightingDojo, MSGBOX_SIGN
	end

SaffronCity_EventScript_GymSign::
	lockall
	famechecker FAMECHECKER_SABRINA, 0
	msgbox SaffronCity_Text_GymSign
	releaseall
	end

SaffronCity_EventScript_TrainerTips1::
	msgbox SaffronCity_Text_FullHealCuresStatus, MSGBOX_SIGN
	end

SaffronCity_EventScript_TrainerTips2::
	msgbox SaffronCity_Text_GreatBallImprovedCatchRate, MSGBOX_SIGN
	end

SaffronCity_EventScript_SilphCoSign::
	msgbox SaffronCity_Text_SilphCoSign, MSGBOX_SIGN
	end

SaffronCity_EventScript_MrPsychicsHouseSign::
	msgbox SaffronCity_Text_MrPsychicsHouse, MSGBOX_SIGN
	end

SaffronCity_EventScript_SilphProductSign::
	msgbox SaffronCity_Text_SilphsLatestProduct, MSGBOX_SIGN
	end

SaffronCity_EventScript_TrainerFanClubSign::
	msgbox SaffronCity_Text_TrainerFanClubSign, MSGBOX_SIGN
	end

SaffronCity_EventScript_GymEntrance::
	goto_if_set FLAG_DEFEATED_SABRINA, EventScript_ReleaseEnd
	lock
	applymovement LOCALID_SAFFRON_GYMKEEPER, SaffronCity_Mov_GuardHalt
	applymovement LOCALID_PLAYER, SaffronCity_Mov_PlayerStepBack
	checkgympartylimit TRAINER_LEADER_SABRINA
	buffernumberstring STR_VAR_1, VAR_0x8001
	msgbox SaffronCity_Text_GymGateKeeper_Halt, MSGBOX_DEFAULT
	delay 20
	checkgymlevelcap TRAINER_LEADER_SABRINA
	goto_if_eq VAR_RESULT, FALSE, SaffronCity_EventScript_GymGateKeeperDenyLevel
	checkgympartylimit TRAINER_LEADER_SABRINA
	goto_if_eq VAR_RESULT, TRUE, SaffronCity_EventScript_GymGateKeeperAllowEntry
	msgbox SaffronCity_Text_GymGateKeeper_Deny, MSGBOX_DEFAULT
SaffronCity_EventScript_GymGateKeeperTurnAway::
	applymovement LOCALID_SAFFRON_GYMKEEPER, SaffronCity_Mov_GuardReset
	waitmovement LOCALID_SAFFRON_GYMKEEPER
	release
	end

SaffronCity_EventScript_GymGateKeeperDenyLevel::
	call EventScript_GymLevelCapDeny
	goto SaffronCity_EventScript_GymGateKeeperTurnAway

SaffronCity_EventScript_GymGateKeeperAllowEntry::
	msgbox SaffronCity_Text_GymGateKeeper_Allow, MSGBOX_DEFAULT
	applymovement LOCALID_SAFFRON_GYMKEEPER, SaffronCity_Mov_GuardReset
	waitmovement LOCALID_SAFFRON_GYMKEEPER
	applymovement LOCALID_PLAYER, SaffronCity_Mov_PlayerEnterGym
	waitmovement LOCALID_PLAYER
	release
	end

SaffronCity_Mov_GuardHalt:
	face_left
	walk_left
	face_down
	step_end

SaffronCity_Mov_PlayerStepBack:
	walk_down
	face_up
	step_end

SaffronCity_Mov_GuardReset:
	face_right
	walk_right
	face_down
	step_end

SaffronCity_Mov_PlayerEnterGym:
	walk_up
	step_end
