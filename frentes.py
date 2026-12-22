"""Locations: 20 base engine locations + 183 official Marvel Snap locations. Names <=9 letters."""

FRENTES = {
    "Forge": ('forja', 'Cards here get +2 Power.'),
    "Swamp": ('pantano', 'Cards costing 1 or less get +3.'),
    "Harbor": ('nada', 'No effect.'),
    "Abyss": ('abismo', 'Cards here are destroyed after turn 4.'),
    "Market": ('compra', 'Play a card here to draw 1.'),
    "Glacier": ('geleira', 'Cards costing 4 or more get -2.'),
    "Arena": ('arena', 'Cards with no ability get +3.'),
    "RuinsOld": ('ruinas', 'Only 2 cards per side.'),
    "Altar": ('altar', 'Power here counts double in tiebreaks.'),
    "Volcano": ('vulcao', 'End of turn: -1 to all cards here.'),
    "Garden": ('jardim', 'End of turn: +1 to all cards here.'),
    "Reactor": ('usina', 'Winning side here gets +1 energy.'),
    "Crypt": ('cripta', 'Adds a 1-Power Spirit to each side.'),
    "Tower": ('torre', 'No cards can be played here on turn 6.'),
    "Moat": ('fosso', "Cards costing 5+ can't be played here."),
    "SanctumOld": ('santuario', "Cards can't be destroyed here."),
    "Echo": ('eco', 'On Reveal effects happen twice here.'),
    "Silence": ('silencio', "On Reveal effects don't work here."),
    "Library": ('biblio', 'Each side draws 2 cards.'),
    "Plains": ('planicie', 'The side with more cards gets +3.'),
    "AltarDth": ("altardth", "After you play a card here, destroy it to get +2 Energy next turn."),  # Altar of Death
    "Asgard": ("asgard", "After turn 4, whoever is winning here draws 2 cards."),  # Asgard
    "AsteroidM": ("asteroidm", "After you play a 3 or 4-Cost card, move it here."),  # Asteroid M
    "Atlantis": ("sozinho", "If you only have one card here, it has +5 Power."),  # Atlantis
    "Attilan": ("attilan", "After turn 3, shuffle your hand into your deck. Draw 3 cards."),  # Attilan
    "Avengers": ("force_t5", "On turn 5, all cards must be played here."),  # Avengers Compound
    "BarSinst": ("barsinister", "After you play a card here, fill this location with copies of it."),  # Bar Sinister
    "BarNoName": ("barnoname", "Whoever has the least Power here wins this location."),  # Bar With No Name
    "Baxter": ("baxter", "Whoever is winning this location gets +3 Power at the others."),  # Baxter Building
    "BigHouse": ("no_456", "4, 5, and 6-Cost cards can't be played here."),  # Big House
    "CampLehi": ("camplehi", "Add a random 3-Cost card to each player's hand."),  # Camp Lehigh
    "CastleZem": ("castlezemo", "The first card you play here switches sides."),  # Castle Zemo
    "CentralPk": ("centralpk", "Add a Squirrel to each location."),  # Central Park
    "Cloning": ("cloning", "After you play a card here, add a copy to your hand."),  # Cloning Vats
    "CollMine": ("collmine", "Fill this location with Rocks. Skip a turn to destroy your Rocks."),  # Collapsed Mine
    "Crimson": ("no_123", "1, 2, and 3-Cost cards can't be played here."),  # Crimson Cosmos
    "CrownCity": ("crowncity", "Whoever is winning here gives +4 Power to adjacent locations."),  # Crown City
    "DailyBug": ("dailybug", "Get a copy of a random card in your opponent's hand."),  # Daily Bugle
    "DangerRm": ("dangerroom", "Cards played here have a 25% chance to be destroyed."),  # Danger Room
    "DarkDim": ("darkdim", "Cards here are not revealed until the game ends."),  # Dark Dimension
    "DeathDom": ("deathdom", "After you play a card here, destroy it."),  # Death's Domain
    "DeepSpace": ("deepspace", "Card text is disabled here."),  # Deep Space
    "DistrictX": ("districtx", "Replace both decks with 10 random cards."),  # District X
    "DreamDim": ("dreamdim", "On turn 5, cards cost 1 more."),  # Dream Dimension
    "Ego": ("ego", "Ego takes over and plays your cards for you."),  # Ego
    "Elysium": ("pantano", "Cards cost 1 less."),  # Elysium
    "Eternity": ("eternity", "After turn 3, add a Rock to the losing player's side."),  # Eternity Range
    "FiskTower": ("fisktower", "When a card moves here, afflict it with -4 Power."),  # Fisk Tower
    "Flooding": ("last_turn", "This is the last turn cards can be played here."),  # Flooding
    "GreatWeb": ("nada", "After each turn, move one random card to the Web for one player."),  # Great Web
    "GammaLab": ("gammalab", "After turn 3, transform all cards here into the Hulk."),  # Gamma Lab
    "GrandCent": ("grandcent", "After turn 5, put a card from each player's hand here."),  # Grand Central
    "Hala": ("hala", "After turn 4, destroy all cards controlled by the player losing here."),  # Hala
    "HellsKit": ("hellskit", "Draw a 1-Cost card from your deck."),  # Hell's Kitchen
    "Hellfire": ("no_1", "1-Cost cards can't be played here."),  # Hellfire Club
    "HotelInf": ("hotelinf", "After you play a card here, destroy the top card of your opponent's deck."),  # Hotel Inferno
    "Hub": ("compra", "Add a random card to each player's hand."),  # Hub (The Hub)
    "IceBox": ("icebox", "Give a card in each player's hand +1 Cost."),  # Ice Box
    "IsleSil": ("islesil", "Ongoing effects are disabled here."),  # Isle of Silence
    "Jotunheim": ("vulcao", "After each turn, afflict cards here with -1 Power."),  # Jotunheim
    "KamarTaj": ("eco", "On Reveal effects happen twice here."),  # Kamar-Taj
    "Knowhere": ("silencio", "On Reveal effects do not happen at this location."),  # Knowhere
    "Krakoa": ("krakoa", "The first card you play here adds its Power to the top card of your deck."),  # Krakoa
    "KunLun": ("kunlun", "When a card moves here, give it +2 Power."),  # Kun-Lun
    "Kyln": ("ate_turno4", "You can't play cards here after turn 4."),  # Kyln
    "Lamentis": ("lamentis", "Draw 3 cards. Destroy both decks."),  # Lamentis-1
    "Limbo": ("turno7", "There is a turn 7 this game."),  # Limbo
    "LosDiabl": ("losdiabl", "After turn 3, ruin another location."),  # Los Diablos Base
    "LukesBar": ("lukesbar", "After you play a card here, return it to your hand."),  # Luke's Bar
    "Machine": ("machine", "After you play a card here, add a copy to your opponent's hand."),  # Machineworld
    "Madripoor": ("madripoor", "Cards cost 1 less for the player with the lowest Power here."),  # Madripoor
    "Milano": ("so_turno5", "You can only play cards here on turn 5."),  # Milano
    "Mindscape": ("mindscape", "At the start of turn 6, swap hands."),  # Mindscape
    "MiniLab": ("sem_t345", "On turns 3, 4, and 5, no cards can be added here."),  # Miniaturized Lab
    "MirrorDim": ("mirrordim", "On turn 4, turn into one of the other locations."),  # Mirror Dimension
    "MojoWorld": ("planicie", "Whoever has more cards here gets +100 Power."),  # Mojo World
    "MonIsland": ("monsterisle", "Add a 10-Power Monster here for each player."),  # Monster Island
    "MonMetro": ("monmetro", "The card with the highest Power here gets +3 Power."),  # Monster Metropolis
    "Morag": ("morag", "You can't play your first card here each turn."),  # Morag
    "MtVesuv": ("nada", "Players can't retreat after turn 5."),  # Mount Vesuvius
    "MuirIsle": ("jardim", "After each turn, give cards here +1 Power."),  # Muir Island
    "Murderwd": ("murderwd", "After turn 3, destroy all cards here."),  # Murderworld
    "Necrosha": ("necrosha", "Cards here have -2 Power."),  # Necrosha
    "NegZone": ("negzone", "Cards here have -3 Power."),  # Negative Zone
    "NewYork": ("newyork", "On turn 6, you can move cards to this location."),  # New York
    "Nidavell": ("nidavell", "Cards here have +5 Power."),  # Nidavellir
    "NovaRoma": ("compra", "Draw a card."),  # Nova Roma
    "Olympia": ("biblio", "Draw 2 cards."),  # Olympia
    "Onslaught": ("eco", "Ongoing effects here are doubled."),  # Onslaught's Citadel
    "Orchis": ("orchis", "After you play a card here, add a Sentinel to your hand."),  # Orchis Forge
    "Oscorp": ("oscorp", "After turn 3, all cards here swap sides."),  # Oscorp Tower
    "Peak": ("peak", "Each card in your hand swaps its Power and Cost."),  # Peak (The Peak)
    "PetMans": ("force_t5", "On turn 5, all cards must be played here."),  # Pet Mansion
    "Pegasus": ("pegasus", "+5 Energy this turn."),  # Project Pegasus
    "QuantReal": ("quantreal", "After you play a card here, set its base Power to 2."),  # Quantum Realm
    "QuantTun": ("quanttun", "After you play a card here, swap it with a card in your deck."),  # Quantum Tunnel
    "Raft": ("raft", "Whoever fills this location first draws a 6-Cost card. It costs 0."),  # Raft (The Raft)
    "Rickety": ("rickety", "After each turn, if there is more than one card here, destroy them."),  # Rickety Bridge
    "Sakaar": ("sakaar", "Put a card from each player's hand here."),  # Sakaar
    "Sanctum": ("bloqueado", "Cards can't be played here."),  # Sanctum Sanctorum
    "SavageLnd": ("savageland", "Add two Raptors to each side of this location."),  # Savage Land
    "Sewer": ("sewer", "Cards here have -1 Power."),  # Sewer System
    "Shadowlnd": ("shadowland", "Add a -2 Power Ninja to each side here."),  # Shadowland
    "ShurisLab": ("shurilab", "After you play a card here, double its Power."),  # Shuri's Lab
    "SinLondon": ("sinlondon", "After you play a card here, add a copy to another location."),  # Sinister London
    "Sokovia": ("sokovia", "Discard a card from each player's hand."),  # Sokovia
    "SpaceThrn": ("so_um", "Only one card can be here for each player."),  # Space Throne
    "StarkTwr": ("starktwr", "After turn 5, give all cards here +2 Power."),  # Stark Tower
    "Starlight": ("nada", "After turn 4, swap the position of each location."),  # Starlight Citadel
    "StrangeAc": ("strangeac", "After turn 5, move all cards here to other random locations."),  # Strange Academy
    "Subterran": ("subterran", "Shuffle 5 Rocks into each deck."),  # Subterranea
    "Superflow": ("superflow", "If you have no cards here, +1 Energy each turn."),  # Superflow (The Superflow)
    "TarnaxIV": ("tarnaxiv", "After you play a card here, transform it into another card of the same Cost."),  # Tarnax IV
    "Nexus": ("planicie", "Your Power here is also granted to the other locations."),  # The Nexus
    "Sandbar": ("sandbar", "Cards with abilities can't be played here."),  # The Sandbar
    "Vault": ("torre", "Cards can't be played here on turn 6."),  # The Vault
    "ThroneRm": ("throneroom", "The card(s) with the highest Power here have their Power doubled."),  # Throne Room
    "Tinkerer": ("tinkerer", "+1 Energy this turn."),  # Tinkerer's Workshop
    "Titan": ("titan", "6-Cost cards cost 1 less."),  # Titan
    "Triskel": ("triskel", "Fill each player's hand with random cards."),  # Triskelion (The Triskelion)
    "TVA": ("turno7", "End the game after turn 4."),  # TVAs (TVA)
    "ValleyHnd": ("valleyhnd", "After turn 5, revive your destroyed cards here."),  # Valley of the Hand
    "VibMines": ("vibmines", "After you play a card here, shuffle 3 Vibranium into your deck."),  # Vibranium Mines
    "Vormir": ("vormir", "The next card you play here is destroyed."),  # Vormir
    "Wakanda": ("santuario", "Cards here can't be destroyed."),  # Wakanda
    "WakEmbass": ("wakembass", "Give all cards in players' hands +2 Power."),  # Wakandan Embassy
    "WarriorF": ("warriorf", "After each turn, cards here fight! Destroy the weakest one(s)."),  # Warrior Falls
    "WashDC": ("washdc", "Cards with no abilities have +3 Power here."),  # Washington D.C.
    "Weirdwld": ("weirdwld", "Both players draw from their opponent's deck."),  # Weirdworld
    "Westview": ("westview", "Turn 4, this turns into a new location."),  # Westview
    "WhiteHot": ("whitehot", "First to fill this gets +3 Max Energy."),  # White Hot Room
    "WhitePal": ("whitepal", "Copy the highest-Cost card in your opponent's hand."),  # White Palace
    "Worldship": ("worldship", "Destroy the other locations."),  # Worldship
    "XMansion": ("xmansion", "After turn 3, add a random card here for each player."),  # X-Mansion
    "Xandar": ("xandar", "Cards here have +1 Power."),  # Xandar
    "AsgardBes": ("asgardbesieged", "After turn 3, The Destroyer joins the winning side."),  # Asgard Besieged
    "AstralPla": ("astralplane", "After this turn, add a 0-Power copy of a hand card here."),  # Astral Plane
    "AuntMays": ("auntmays", "Next card played here gets +3 Power and moves."),  # Aunt May's
    "BlackVort": ("blackvortex", "Next card played here becomes a random 6-Cost card."),  # Black Vortex
    "BrooklynB": ("brooklynbridge", "No cards can be played here two turns in a row."),  # Brooklyn Bridge
    "Camelot": ("camelot", "After turn 5, all cards here are set to 5 Power."),  # Camelot
    "Cancun": ("cancun", "Power here doesn't count toward winning."),  # Cancun
    "CastleBla": ("castleblackstone", "The player winning here gains +1 Energy each turn."),  # Castle Blackstone
    "CaveOfDra": ("caveofthedragon", "After turn 4, add a random 5+ Cost card to each side."),  # Cave of the Dragon
    "Celestial": ("celestialburialground", "Discard a card and replace it with one of equal Cost."),  # Celestial Burial Ground
    "Celestia2": ("celestialcircuit", "After turn 4, hand cards cost 1 less if 12+ Power here."),  # Celestial Circuit
    "Chronosph": ("chronospheresphinx", "Copy your deck's highest-Cost card into your hand."),  # Chronosphere Sphinx
    "Clubhouse": ("clubhouse", "Filling it gives allies at other locations +1 Power."),  # Clubhouse
    "CrimsonCi": ("crimsoncitadel", "Next play here steals 2 Power from a random enemy."),  # Crimson Citadel
    "Destroyed": ("destroyedmansion", "Add a Rock here and a Vibranium to your hand."),  # Destroyed Mansion
    "Ebonshire": ("ebonshire", "Draw the bottom card of your deck."),  # Ebonshire
    "EmpireSta": ("empirestateuniversity", "On turn 6, gain +2 Energy."),  # Empire State University
    "EssexsLab": ("essexslab", "After turn 4, destroy a card; allies here split its Power."),  # Essex's Lab
    "EternalsA": ("eternalsark", "After turn 5, flood the other locations."),  # Eternals' Ark
    "FEAST": ("feast", "After a card is played here, all players gain +1 Energy next turn."),  # F.E.A.S.T.
    "Fractured": ("fracturedfrontier", "Your rightmost card costs 2 less this turn."),  # Fractured Frontier
    "Fracture2": ("fracturedoutpost", "Draw a 3-Cost card from your deck."),  # Fractured Outpost
    "Genosha": ("genosha", "After turn 5, all but your highest-Cost card here are destroyed."),  # Genosha
    "GreatPort": ("greatportal", "Add a random 10+ Power card to your hand."),  # Great Portal
    "Hospice": ("hospice", "Power changes to cards here are doubled."),  # Hospice
    "IslandPri": ("islandprison", "Cards here can't move."),  # Island Prison
    "JeanGreyS": ("jeangreyschool", "On turn 5, cards here become Moveable."),  # Jean Grey School
    "Klyntar": ("klyntar", "After turn 4, allies here merge into a Symbiote."),  # Klyntar
    "Kvch": ("kvch", "Add a random Activate card here for each player."),  # Kvch
    "Lechuguil": ("lechuguilla", "After a play here, shuffle 3 Rocks into your deck."),  # Lechuguilla
    "Lemuria": ("lemuria", "No cards are revealed this turn."),  # Lemuria
    "MoshPit": ("moshpit", "End of turn, front-row cards here gain +1 Power."),  # Mosh Pit
    "NiamhsLak": ("niamhslake", "Draw a 4-Cost card from your deck."),  # Niamh's Lake
    "NoorDimen": ("noordimension", "After a play here, add a Djinn to your hand."),  # Noor Dimension
    "OttosLab": ("ottoslab", "Next card played here pulls an enemy hand card to the enemy side."),  # Otto's Lab
    "OurLadyOf": ("ourladyofsaints", "When revealed cards fill it, they merge into a Symbiote."),  # Our Lady of Saints
    "Panoptich": ("panoptichron", "Created cards here gain +2 Power."),  # Panoptichron
    "ParkerInd": ("parkerindustries", "+2 Energy this turn, but only 1 card can be played."),  # Parker Industries
    "PitOfExil": ("pitofexile", "Cards with 10+ Power can't be played here."),  # Pit of Exile
    "PizzaPlac": ("pizzaplace", "Add 2 Pizza Slices to your hand."),  # Pizza Place
    "Prosceniu": ("proscenium", "Cards reveal here with +2 Power."),  # Proscenium
    "PyramidOf": ("pyramidoframatut", "End of turn, add a 3-Power Rock to hand if you have none."),  # Pyramid of Rama-Tut
    "ReedsLab": ("reedslab", "+1 Energy each turn if your side here is full."),  # Reed's Lab
    "RocketPad": ("rocketpad", "After turn 4, the winning side here gets +1 Power."),  # Rocket Pad
    "RoundTabl": ("roundtable", "Cards costing 4 or more cost 1 less."),  # Round Table
    "SacredTim": ("sacredtimeline", "The first to fill it gets a copy of their opening hand."),  # Sacred Timeline
    "SakaarGra": ("sakaargrandprix", "After turn 4, the winner here gains +1 Max Energy."),  # Sakaar Grand Prix
    "Sanctuary": ("sanctuaryii", "Add a random Infinity Stone to your hand."),  # Sanctuary II
    "SanctumIn": ("sanctuminfinitum", "Discard a card; filling this returns it with +5 Power."),  # Sanctum Infinitum
    "Sandcastl": ("sandcastle", "After turn 5, the game ends."),  # Sandcastle
    "Smithsoni": ("smithsonianmuseum", "Allies here gain +1 Power per Ongoing among them."),  # Smithsonian Museum
    "SpiderIsl": ("spiderisland", "After a play here, move that card."),  # Spider Island
    "StarBrand": ("starbrandcrater", "With 10+ Power here, gain +1 Energy each turn."),  # Star Brand Crater
    "StarkIndu": ("starkindustries", "After turn 4, split +8 Power among cards here."),  # Stark Industries
    "TaLo": ("talo", "End of turn, +1 Power to a character in each hand."),  # Ta Lo
    "TacoTruck": ("tacotruck", "Add a Chimichanga to your hand."),  # Taco Truck
    "Abbey": ("abbey", "The first to put exactly 2 cards here draws a card."),  # The Abbey
    "Bifrost": ("bifrost", "After turn 4, move all cards one location to the right."),  # The Bifrost
    "SeventhCo": ("seventhcosmos", "Replace all locations."),  # The Seventh Cosmos
    "Thunderbo": ("thunderboltstower", "After turn 5, all cards here get -2 Power."),  # Thunderbolts Tower
    "TimeTheat": ("timetheater", "Instead of your next draw, copy the last card you drew."),  # Time Theater
    "Tokyo2099": ("tokyo2099", "Cards can't be discarded."),  # Tokyo 2099
    "UndeadMet": ("undeadmetropolis", "After a play here, Horde +1."),  # Undead Metropolis
    "Utopia": ("utopia", "3- and 4-Cost cards cost 1 less."),  # Utopia
    "Valhalla": ("valhalla", "After turn 4, cards here repeat their On Reveal abilities."),  # Valhalla
    "WeaponXFa": ("weaponxfacility", "Discard a card to draw a card."),  # Weapon X Facility
    "WorldForg": ("worldforge", "Each turn, replace one of the other locations."),  # World Forge
    "Yggdrasil": ("yggdrasil", "End of turn, all cards at another location gain +1 Power."),  # Yggdrasil
}

# ----- your lanes from my_content.py (same name = replaces the lane) -----
try:
    from my_content import MY_LANES
except ImportError:
    MY_LANES = []

# Supported lane effect types (engine-implemented). Custom lanes may use any of these.
_TIPOS = {
    "nada", "forja", "pantano", "abismo", "compra", "geleira", "arena", "ruinas",
    "altar", "vulcao", "jardim", "usina", "cripta", "torre", "fosso", "santuario",
    "eco", "silencio", "biblio", "planicie", "turno7", "destruida",
    "bloqueado", "so_um", "so_turno1", "so_turno5", "force_t5", "sem_t345", "ate_turno4",
    "last_turn", "no_456", "no_123", "no_1", "only_6",
    "nidavell", "sozinho", "xandar", "necrosha",
    "asgard", "barsinister", "camplehi", "castlezemo", "centralpk", "cloning", "dangerroom",
    "districtx", "gammalab", "grandcent", "hala", "hellskit", "hotelinf", "icebox",
    "jotunheim", "kunlun", "lamentis", "lakehell", "lukesbar", "machine", "muirisle",
    "novaroma", "olympia", "oscorp", "quantreal", "rickety", "savageland", "shadowland",
    "shurilab", "sinlondon", "sokovia", "starktwr", "subterran", "warriorf", "washdc",
    "xmansion", "monsterisle", "vormir", "bridge",
    "pegasus", "tinkerer", "superflow", "whitehot",
    "sakaar", "triskel", "wakembass", "dailybug", "peak", "worldship",
    "collmine", "altardth", "deathdom", "ego", "attilan", "fisktower",
    "krakoa", "quanttun", "vibmines", "asteroidm", "orchis", "barnoname",
    "baxter", "crowncity",
    "deepspace", "islesil", "weirdwld", "tarnaxiv", "morag", "murderwd",
    "losdiabl", "valleyhnd", "whitepal", "negzone", "sewer",
    "dreamdim", "kunlun", "mindscape", "mirrordim", "newyork", "raft",
    "sandbar", "strangeac", "westview", "madripoor",
    "astralplane", "auntmays", "bifrost", "blackvortex", "boardwalk", "brooklynbridge", "camelot", "castleblackstone", "caveofthedragon", "chronospheresphinx", "crimsoncitadel", "destroyedmansion", "ebonshire", "essexslab", "fracturedoutpost", "genosha", "greatportal", "islandprison", "kvch", "lechuguilla", "moshpit", "niamhslake", "noordimension", "panoptichron", "pitofexile", "pizzaplace", "proscenium", "pyramidoframatut", "reedslab", "rocketpad", "roundtable", "sanctuaryii", "smithsonianmuseum", "spiderisland", "starbrandcrater", "starkindustries", "starkisland", "survivorscamp", "tacotruck", "talo", "throneofdoom", "thunderboltstower", "utopia", "worldforge", "yggdrasil", "zennla",
    "abbey", "asgardbesieged", "cancun", "celestialburialground", "celestialcircuit", "clubhouse", "darkdim", "empirestateuniversity", "eternalsark", "eternity", "feast", "fracturedfrontier", "hospice", "jeangreyschool", "klyntar", "lemuria", "monmetro", "ottoslab", "ourladyofsaints", "parkerindustries", "sacredtimeline", "sakaargrandprix", "sanctuminfinitum", "sandcastle", "seventhcosmos", "throneroom", "timetheater", "titan", "tokyo2099", "undeadmetropolis", "valhalla", "weaponxfacility",
}
for nome, tipo, texto in MY_LANES:
    if not 1 <= len(nome) <= 9 or tipo not in _TIPOS:
        raise SystemExit(f"my_content.py: check lane '{nome}' (name up to 9 letters, valid type).")
    FRENTES[nome] = (tipo, texto)
