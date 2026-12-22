// Parties the rival uses instead of his gTrainers party when the starters came from Johto or Hoenn.
// Each battle keeps one trainer ID per rival starter type. Scripts pick it with VAR_STARTER_MON,
// and GetTrainerParty then picks the party here with VAR_STARTER_SET.
// A battle or party that is missing here falls back to the Kanto party in gTrainers.
const struct RivalPartyVariants gRivalPartyVariants[] = {
    {
        .trainerId = TRAINER_RIVAL_OAKS_LAB_SQUIRTLE,
        .johto = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalOaksLabTotodile) },
        .hoenn = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalOaksLabMudkip) },
    },
    {
        .trainerId = TRAINER_RIVAL_OAKS_LAB_BULBASAUR,
        .johto = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalOaksLabChikorita) },
        .hoenn = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalOaksLabTreecko) },
    },
    {
        .trainerId = TRAINER_RIVAL_OAKS_LAB_CHARMANDER,
        .johto = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalOaksLabCyndaquil) },
        .hoenn = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalOaksLabTorchic) },
    },
    {
        .trainerId = TRAINER_RIVAL_ROUTE22_EARLY_SQUIRTLE,
        .johto = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalRoute22EarlyTotodile) },
        .hoenn = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalRoute22EarlyMudkip) },
    },
    {
        .trainerId = TRAINER_RIVAL_ROUTE22_EARLY_BULBASAUR,
        .johto = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalRoute22EarlyChikorita) },
        .hoenn = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalRoute22EarlyTreecko) },
    },
    {
        .trainerId = TRAINER_RIVAL_ROUTE22_EARLY_CHARMANDER,
        .johto = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalRoute22EarlyCyndaquil) },
        .hoenn = { .party = NO_ITEM_DEFAULT_MOVES(sParty_RivalRoute22EarlyTorchic) },
    },
    {
        .trainerId = TRAINER_RIVAL_CERULEAN_SQUIRTLE,
        .johto = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalCeruleanTotodile) },
        .hoenn = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalCeruleanMudkip) },
    },
    {
        .trainerId = TRAINER_RIVAL_CERULEAN_BULBASAUR,
        .johto = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalCeruleanChikorita) },
        .hoenn = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalCeruleanTreecko) },
    },
    {
        .trainerId = TRAINER_RIVAL_CERULEAN_CHARMANDER,
        .johto = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalCeruleanCyndaquil) },
        .hoenn = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalCeruleanTorchic) },
    },
    {
        .trainerId = TRAINER_RIVAL_SS_ANNE_SQUIRTLE,
        .johto = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalSsAnneTotodile) },
        .hoenn = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalSsAnneMudkip) },
    },
    {
        .trainerId = TRAINER_RIVAL_SS_ANNE_BULBASAUR,
        .johto = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalSsAnneChikorita) },
        .hoenn = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalSsAnneTreecko) },
    },
    {
        .trainerId = TRAINER_RIVAL_SS_ANNE_CHARMANDER,
        .johto = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalSsAnneCyndaquil) },
        .hoenn = { .party = NO_ITEM_CUSTOM_MOVES(sParty_RivalSsAnneTorchic) },
    },
    { .trainerId = TRAINER_NONE },
};
