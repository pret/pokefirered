@ Shared by each Gym's exit trigger. The Gym's own script checks
@ its Leader's flag and only comes here while the Leader is unbeaten.
EventScript_GymExitBlocker::
	lock
	msgbox Text_GymNoLeavingMidChallenge, MSGBOX_DEFAULT
	applymovement LOCALID_PLAYER, Movement_GymExitStepBack
	waitmovement 0
	release
	end

Movement_GymExitStepBack:
	walk_up
	step_end

Text_GymNoLeavingMidChallenge::
	.string "OFFICIAL: Once you enter a Gym,\n"
	.string "you can’t leave mid-challenge.\p"
	.string "Defeat the Leader, or concede.$"
