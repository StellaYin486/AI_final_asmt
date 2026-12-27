using Microsoft.Xna.Framework;
using Microsoft.Xna.Framework.Graphics;
using Terraria;
using Terraria.ID;
using Terraria.ModLoader;
using Terraria.GameContent.UI.BigProgressBar;

namespace RoofDuel;

// Real tML content, registered separately from the client-only input plugin.
// No item/recipe, progression data, loot, map icon or natural spawn pool entry.
// The only caller is the local FocusLab arena. It refreshes timeLeft each step.
public sealed class RoofDuel : Mod { }

public sealed class Sukuna : ModNPC
{
    public override string Texture => "RoofDuel/King";
    public override void SetStaticDefaults()
    {
        NPCID.Sets.NPCBestiaryDrawOffset.Add(Type, new NPCID.Sets.NPCBestiaryDrawModifiers { Hide = true });
    }
    public override void SetDefaults()
    {
        NPC.width=26;
        NPC.height=46;
        NPC.aiStyle=-1;
        NPC.lifeMax=72000;
        NPC.damage=0;
        NPC.defense=0;
        NPC.knockBackResist=0;
        NPC.boss=true;
        NPC.npcSlots=1;
        NPC.BossBar=Main.BigBossProgressBar.NeverValid;
        NPC.noGravity=true;
        NPC.noTileCollide=true;
        NPC.lavaImmune=true;
        NPC.value=0;
        NPC.netAlways=false;
        NPC.dontCountMe=true;
        NPC.chaseable=true;
        NPC.HitSound=null;
        NPC.DeathSound=null;
    }
    public override bool CheckActive()=>false;
    public override bool PreKill()=>false;
    public override bool CanHitPlayer(Player player,ref int cooldownSlot)=>false;
    public override bool? DrawHealthBar(byte hbPosition,ref float scale,ref Vector2 position)=>false;
    public override bool PreDraw(SpriteBatch batch,Vector2 screenPos,Color c)=>false;
    // If the arena owner goes away without a world unload, retire the actor.
    public override void AI()
    {
        if (Main.netMode!=NetmodeID.SinglePlayer || ++NPC.localAI[3] > 6)
            NPC.active=false;
    }
}

public sealed class FlyingCut : ModProjectile
{
    public override string Texture => "RoofDuel/Blade";
    public override void SetDefaults()
    {
        Projectile.width=12;
        Projectile.height=12;
        Projectile.aiStyle=-1;
        Projectile.friendly=false;
        Projectile.hostile=true;
        Projectile.timeLeft=116;
        Projectile.penetrate=1;
        Projectile.tileCollide=false;
        Projectile.ignoreWater=true;
        Projectile.extraUpdates=0;
    }
    public override bool PreDraw(ref Color lightColor)=>false;
}
