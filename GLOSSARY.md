# Gun System

A weapon simulation with a range to try the weapons on: a player picks a weapon, shoots dummies, and reads reports on how the weapons compare.

## Language

### Weapons

**Weapon**:
One entry in the catalog, with the stats that never change while it is fired.
_Avoid_: Gun, except in text the player reads

**Held weapon**:
One player's copy of a **Weapon**, with the rounds left in it. It starts unloaded, and loading it is the player's job.
_Avoid_: Loaded weapon, loadout

**Weapon class**:
The kind of **Weapon**: Pistol, SMG, Shotgun, Assault, Sniper or LMG.
_Avoid_: Weapon type

**Category**:
The group a **Weapon class** belongs to: Small Arms, Medium Arms or Large Arms.

**Fire mode**:
How many rounds a **Weapon** fires on one **Trigger pull**: single shot, 3 round burst or fully automatic.

**Magazine**:
One full load of a **Weapon**, whatever its reload style.

**Base range**:
The **Distance** out to which a **Weapon** does its full damage. Past it, shots get harder to land and weaker.

**Max range**:
The **Distance** past which a **Weapon** cannot hit at all.

### Shooting

**Trigger pull**:
One press of the trigger, firing 1, 3 or the chosen number of rounds by **Fire mode**.

**String**:
The rounds of one **Trigger pull**, counted from 1. Spray widens along it.

**Target**:
What a shot is aimed at: its **Distance**, its size, its cover, and whether it is moving.

**Distance**:
How far a **Target** stands from the shooter, in metres.
_Avoid_: Range

**Dice**:
The rolls behind a shot.

### The range

**Range**:
The place where a player fires a **Held weapon** at a **Dummy**.
_Avoid_: Range for how far away something is; that is **Distance**

**Lane distances**:
The seven **Distances** a **Dummy** can stand at on the **Range**.

**Dummy**:
A **Target** with health that stands on the **Range**.

**Range session**:
One player's time on the **Range**: their **Held weapon**, **Dummy**, **Fire mode** and **Shot log**.

**Shot log**:
The last six **Trigger pulls** of a **Range session**.

**Live fire**:
One of the two ways the **Range** page works: each action is answered in place, and a **Trigger pull** gets a **Replay**.

**Forms**:
The other way the **Range** page works: each action loads the page again.

**Replay**:
**Live fire** playing a **Trigger pull** shot by shot.

### Progress

**Progress**:
What follows a player between visits: their **Range session** and their **Destroyed count**.

**Destroyed count**:
The **Dummies** a player has destroyed.

**Portfolio account**:
The login from the portfolio site.

**Account copy**:
The **Progress** kept for a **Portfolio account**.

### Reports

**Bulk fire report**:
Whole **Magazines** of one **Weapon** fired at one **Dummy**.

**Balance report**:
Every **Weapon** and **Fire mode** against every **Dummy** size at every one of the **Lane distances**, 15 **Magazines** each.
