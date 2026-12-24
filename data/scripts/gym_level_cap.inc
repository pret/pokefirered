@ Shared by the official at each Gym's entrance, for a party that
@ fails checkgymlevelcap (Hard Mode only).
EventScript_GymLevelCapDeny::
	buffernumberstring STR_VAR_1, VAR_0x8001
	msgbox Text_GymLevelCapDeny, MSGBOX_DEFAULT
	return

Text_GymLevelCapDeny::
	.string "OFFICIAL: In HARD MODE, no POKéMON\n"
	.string "above Lv. {STR_VAR_1} may enter this GYM.\p"
	.string "Please deposit those POKéMON\n"
	.string "at a PC and return.$"
