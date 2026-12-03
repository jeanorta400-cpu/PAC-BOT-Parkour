import pygame, sys, random
from pathlib import Path

pygame.init()
SW, SH = 1000, 650
screen = pygame.display.set_mode((SW, SH))
pygame.display.set_caption('Pac Bot Juego')
clock = pygame.time.Clock()
FPS = 60
ROOT = Path(__file__).parent
AS = ROOT / 'assets'
FONT = pygame.font.SysFont('arial', 25)
SMALL = pygame.font.SysFont('arial', 18)
BIG = pygame.font.SysFont('arial', 54, bold=True)


def load_image(path, size=None):
    try:
        im = pygame.image.load(str(path)).convert_alpha()
        if size: im = pygame.transform.smoothscale(im, size)
        return im
    except (pygame.error, OSError):
        return None


def load_frames(folder, size=(76, 82)):
    out = []
    if folder.exists():
        for path in sorted(folder.glob('*.png')):
            im = load_image(path, size)
            if im: out.append(im)
    return out

pink_anim = {k: load_frames(AS/'fantasma_rosa'/k) for k in ('idle','run','jump','fall')}
blue_anim = {k: load_frames(AS/'fantasma'/k) for k in ('idle','run','jump','fall')}

# Sprites principales de alta calidad, basados en las referencias enviadas.
red_main = load_frames(AS/'personajes_principales', size=(76, 82))
red_main_img = load_image(AS/'personajes_principales'/'fantasma_rojo.png', (76, 82))


# Animaciones propias del fantasma rojo, recortadas del spritesheet enviado.
red_anim = {k: load_frames(AS/'fantasma_rojo'/k) for k in ('idle','run','jump','fall')}

cover = load_image(AS/'portada.png', (SW, SH))

# Pantallas ilustradas de transicion y victoria
transition_images = [load_image(AS/'transiciones'/n, (SW, SH)) for n in ('entrada_bosque.png','transicion_hielo.png','transicion_volcan.png')]
victory_image = load_image(AS/'transiciones'/'victoria_final.png', (SW, SH))
transition_titles = ['EL REINO NOCTURNO','MUNDO DE HIELO','MUNDO VOLCÁN']
transition_subtitles = ['¡La aventura comienza!','¡Portal hacia el siguiente mundo!','¡Ultimo desafio!']
transition_timer = 0
transition_target_world = 0
world_data = [
    ('MUNDO NOCTURNO', AS/'clasico'/'fondo.png', (20,50,125)),
    ('MUNDO DE HIELO', AS/'hielo'/'PACBOT_MUNDO_HIELO_ASSETS'/'fondo'/'fondo.png', (35,80,180)),
    ('MUNDO VOLCÁN', AS/'volcan'/'fondo.png', (125,35,45)),
]
WORLD_W, WORLD_H = 1600, 2600
world_bgs=[]
for name,path,color in world_data:
    raw=load_image(path)
    world_bgs.append(pygame.transform.scale(raw,(WORLD_W,WORLD_H)) if raw else None)

# Plataformas distintas por mundo: hierba, hielo y roca volcánica.
platform_art_by_world = {
    0: [load_image(AS/'clasico'/n) for n in ('plataforma_corta.png','plataforma_mediana.png','plataforma_larga.png','plataforma_flotante.png')],
    1: [load_image(AS/'hielo'/'plataformas'/n) for n in ('plataforma_hielo_corta.png','plataforma_hielo.png')],
    2: [load_image(AS/'volcan'/'plataformas'/n) for n in ('plataforma_corta.png','plataforma_mediana.png','plataforma_larga.png','plataforma.png')],
}
door_img=load_image(AS/'clasico'/'puerta.png',(132,166))

# Each route uses small vertical rises and broad platforms, keeping every jump reachable.
def make_level(world):
    floor = pygame.Rect(0, WORLD_H-60, WORLD_W, 60)
    plats=[floor]
    ys=[2380,2225,2070,1915,1760,1605,1450,1295,1140,985,830,675,520,365,210]
    xs_by_world=[
        [180,420,220,610,360,100,510,240,650,380,100,500,250,620,340],
        [220,540,260,650,390,130,520,280,620,350,100,480,240,610,350],
        [100,430,220,600,350,120,500,260,640,380,120,520,280,600,330]
    ]
    xs=xs_by_world[world]
    for x,y in zip(xs,ys):
        plats.append(pygame.Rect(x,y,350,30))
    # hazards are deliberately placed away from the mandatory jump landings
    if world==0: hazards=[pygame.Rect(1040,WORLD_H-60,170,26), pygame.Rect(880,1760,130,24)]
    elif world==1: hazards=[pygame.Rect(0,WORLD_H-60,150,26), pygame.Rect(1050,1450,140,24), pygame.Rect(0,830,130,24)]
    else: hazards=[pygame.Rect(1200,WORLD_H-60,160,26), pygame.Rect(900,1140,130,24)]
    return plats, hazards

class Player:
    def __init__(self,x,y,keys,animations,label):
        self.rect=pygame.Rect(x,y,60,68); self.x=float(x); self.y=float(y)
        self.vx=0.0; self.vy=0.0; self.keys=keys; self.animations=animations; self.label=label
        self.speed=5.8; self.accel=.88; self.drag=.80; self.jump_force=-16.8; self.gravity=.50
        self.grounded=False; self.face=1; self.frame_tick=0; self.jump_buffer=0; self.coyote=0; self.enemy_cooldown=0; self.has_power=False; self.power_charge=0
    def queue_jump(self): self.jump_buffer=10
    def update(self,key_state,platforms):
        left,right,jump=self.keys
        direction=int(key_state[right])-int(key_state[left])
        if direction:
            self.vx += direction*self.accel
            self.vx=max(-self.speed,min(self.speed,self.vx)); self.face=direction
        else:
            self.vx*=self.drag
            if abs(self.vx)<.15:self.vx=0
        # horizontal motion and wall collision
        self.x+=self.vx; self.rect.x=int(self.x)
        for pl in platforms:
            if self.rect.colliderect(pl):
                if self.vx>0: self.rect.right=pl.left
                elif self.vx<0: self.rect.left=pl.right
                self.x=float(self.rect.x)
        old_bottom=self.rect.bottom
        self.vy=min(self.vy+self.gravity,15)
        self.y+=self.vy; self.rect.y=int(self.y); self.grounded=False
        # Only land when crossing a platform top from above; this avoids false side/underside snaps.
        for pl in platforms:
            if self.rect.colliderect(pl):
                if self.vy>=0 and old_bottom<=pl.top+8:
                    self.rect.bottom=pl.top; self.y=float(self.rect.y); self.vy=0; self.grounded=True
                elif self.vy<0 and self.rect.top<pl.bottom and self.rect.bottom>pl.bottom:
                    self.rect.top=pl.bottom; self.y=float(self.rect.y); self.vy=0
        self.coyote=8 if self.grounded else max(0,self.coyote-1)
        self.jump_buffer=max(0,self.jump_buffer-1)
        if self.jump_buffer and (self.grounded or self.coyote):
            self.vy=self.jump_force; self.grounded=False; self.coyote=0; self.jump_buffer=0
    def draw(self,surface,cx,cy):
        # Aura amarilla suave mientras carga y durante todo el poder especial.
        if self.has_power or self.power_charge > 0:
            pulse = 2 * abs(pygame.math.Vector2(1, 0).rotate(pygame.time.get_ticks()/7).y)
            radius = 43 + int(pulse)
            center = (self.rect.centerx-cx, self.rect.centery-cy)
            aura = pygame.Surface((radius*2+12, radius*2+12), pygame.SRCALPHA)
            pygame.draw.circle(aura, (255, 220, 45, 34), (radius+6, radius+6), radius+2)
            pygame.draw.circle(aura, (255, 225, 55, 205), (radius+6, radius+6), radius, 3)
            surface.blit(aura, (center[0]-radius-6, center[1]-radius-6))
        state='run' if self.grounded and abs(self.vx)>.5 else 'jump' if self.vy<-1 else 'fall' if self.vy>1 else 'idle'
        arr=self.animations.get(state) or self.animations.get('idle') or []
        if not arr:
            pygame.draw.ellipse(surface,(255,80,100) if self.label=='ROJO' else (255,120,210),self.rect.move(-cx,-cy)); return
        self.frame_tick+=1; sprite=arr[(self.frame_tick//5)%len(arr)]
        if self.face<0:sprite=pygame.transform.flip(sprite,True,False)
        surface.blit(sprite,(self.rect.x-cx,self.rect.y-cy))

class Door:
    def __init__(self,r): self.rect=r
    def draw(self,s,cx,cy):
        r=self.rect.move(-cx,-cy)
        if door_img:s.blit(door_img,r)
        else:
            pygame.draw.rect(s,(115,35,180),r,border_radius=16); pygame.draw.rect(s,(245,225,255),r,4,border_radius=16)

class NPC:
    def __init__(self, filename, x, platform_y, message, power=False):
        self.image = load_image(AS/'npcs'/filename, (132, 124))
        self.x = x
        self.platform_y = platform_y
        self.message = message
        self.power = power
        # El PNG ya incluye su pequeña isla/base; el rectángulo activa el poder al aterrizar.
        self.rect = pygame.Rect(x+20, platform_y-28, 92, 26) if power else pygame.Rect(x, platform_y-10, 132, 20)
        self.used = False

    def draw(self, surface, cx, cy):
        if self.image:
            surface.blit(self.image, (self.x-cx, self.platform_y-112-cy))
        else:
            pygame.draw.ellipse(surface, (90,190,255), (self.x-cx,self.platform_y-90-cy,100,80))


class EnemyNPC:
    """Enemigo morado: al tocarlo, devuelve al jugador tres plataformas."""
    def __init__(self, x, y, size=(92, 92)):
        self.image = load_image(AS/'npcs'/'NPC_Enemigo_Morado.png', size)
        # Hitbox compacta: el enemigo queda en la orilla y no ocupa la zona
        # habitual de aterrizaje del salto siguiente.
        self.rect = pygame.Rect(x+16, y-62, 52, 58)
        self.x, self.y = x, y
        self.phase = random.random()*6.28

    def draw(self, surface, cx, cy):
        bob = int(4*pygame.math.Vector2(1,0).rotate(pygame.time.get_ticks()/12 + self.phase).x)
        if self.image:
            surface.blit(self.image, (self.x-cx, self.y-88-cy+bob))
        else:
            pygame.draw.ellipse(surface,(150,35,230),self.rect.move(-cx,-cy))


def make_enemies(world, platforms):
    # Tres enemigos por mundo, colocados en la esquina opuesta al siguiente
    # salto. La zona de aterrizaje hacia la siguiente plataforma queda libre.
    result=[]
    indices=(7,10,13) if world == 0 else (4,8,12)
    for idx in indices:
        if idx >= len(platforms):
            continue
        pl=platforms[idx]
        next_pl=platforms[idx+1] if idx+1 < len(platforms) else None
        if next_pl is None or next_pl.centerx >= pl.centerx:
            ex=pl.left+8                 # siguiente salto a la derecha: enemigo a la izquierda
        else:
            ex=pl.right-112              # siguiente salto a la izquierda: enemigo a la derecha
        result.append(EnemyNPC(ex,pl.top))
    return result


def make_npcs(world):
    # Los NPC decorativos dan mensajes al acercarse. Solo el mago del segundo mundo
    # otorga el salto especial cuando un jugador aterriza sobre su base.
    if world == 0:
        return [NPC('NPC_01_Azul.png', 555, 1760, '¡Tú puedes! Sigue avanzando.')]
    if world == 1:
        return [
            NPC('NPC_02_Morado.png', 410, 1760, '¡Vas muy bien! No te rindas.'),
            NPC('NPC_03_Mago_Azul.png', 310, 1295, '¡Este NPC te hace volar!', True)
        ]
    return [
        NPC('NPC_04_Explorador_Verde.png', 520, 1450, '¡Un salto a la vez, lo lograrás!'),
        NPC('NPC_05_Robot_Dorado.png', 520, 675, '¡Ya casi llegas a la meta!')
    ]


players=[Player(90,WORLD_H-145,(pygame.K_a,pygame.K_d,pygame.K_w),red_anim,'ROJO'),
         Player(165,WORLD_H-145,(pygame.K_LEFT,pygame.K_RIGHT,pygame.K_UP),pink_anim,'ROSA')]
world=0; lives=3; platforms,hazards=make_level(world); door=Door(pygame.Rect(720,42,132,166))
npcs=make_npcs(world)
enemies=make_enemies(world,platforms)
camx=0.0; camy=WORLD_H-SH; state='menu'; door_timer=None
zoom=1.0; VIEW_W=SW; VIEW_H=SH; display=screen
power_message_timer=0
status_message=''
status_message_until=0
stars=[(random.randrange(WORLD_W),random.randrange(WORLD_H),random.choice((1,2,3))) for _ in range(180)]
platform_scale_cache={}


def reset_players(keep_power=False):
    for i,p in enumerate(players):
        p.x=90+i*75; p.y=WORLD_H-145; p.rect.topleft=(int(p.x),int(p.y)); p.vx=p.vy=0; p.jump_buffer=0; p.coyote=0; p.grounded=False; p.enemy_cooldown=0; p.power_charge=0
        if not keep_power:
            p.jump_force=-16.8; p.has_power=False


def load_world(index):
    global world,platforms,hazards,door,camx,camy,door_timer,npcs,enemies,power_message_timer,status_message,status_message_until
    world=index; platforms,hazards=make_level(world); door=Door(pygame.Rect(720,42,132,166)); door_timer=None
    npcs=make_npcs(world); enemies=make_enemies(world,platforms); power_message_timer=0; status_message=''; status_message_until=0
    # El poder conseguido en hielo se conserva al entrar al volcán.
    reset_players(keep_power=(index==2)); camx=0; camy=WORLD_H-SH


def draw_text(txt,pos,color=(255,255,255),font=SMALL,center=False):
    im=font.render(txt,True,color); r=im.get_rect()
    if center: r.center=pos
    else: r.topleft=pos
    screen.blit(im,r)


def draw_background():
    bg=world_bgs[world]
    if bg:screen.blit(bg,(-int(camx),-int(camy)))
    else:
        screen.fill(world_data[world][2])
        for sx,sy,rad in stars:
            pygame.draw.circle(screen,(170,210,255),(sx-int(camx),sy-int(camy)),rad)


def draw_platforms():
    for i,pl in enumerate(platforms):
        r=pl.move(-int(camx),-int(camy))
        if i==0:
            floor_colors=[(35,105,48),(95,190,235),(110,38,30)]
            edge_colors=[(150,245,85),(235,250,255),(255,155,45)]
            pygame.draw.rect(screen,floor_colors[world],r)
            pygame.draw.rect(screen,edge_colors[world],(r.x,r.y,r.w,8))
            continue
        art_list=platform_art_by_world.get(world, [])
        art=art_list[(i-1)%len(art_list)] if art_list else None
        if art:
            size=(r.w,max(48,r.h+25)); cache_key=(world,(i-1)%len(art_list),size)
            scaled=platform_scale_cache.get(cache_key)
            if scaled is None:
                # Recorta solo el margen vacío del PNG para que la plataforma
                # ocupe su ancho visual completo, sin modificar su colisión.
                if world == 2:
                    bbox = art.get_bounding_rect(min_alpha=12)
                    visible_art = art.subsurface(bbox).copy() if bbox.width and bbox.height else art.copy()
                else:
                    visible_art = art
                scaled=pygame.transform.smoothscale(visible_art,size)
                platform_scale_cache[cache_key]=scaled
            if world == 2:
                # Base volcánica opaca detrás del PNG: evita huecos invisibles
                # y conserva el mismo tamaño y posición de las plataformas.
                body = pygame.Rect(r.x, r.y-5, r.w, r.h+24)
                pygame.draw.rect(screen,(76,31,43),body,border_radius=7)
                pygame.draw.rect(screen,(145,52,39),(body.x,body.y+9,body.w,body.h-9),border_radius=5)
                pygame.draw.rect(screen,(255,151,55),(body.x,body.y,body.w,7),border_radius=4)
                pygame.draw.line(screen,(255,207,104),(body.x+5,body.y+2),(body.right-5,body.y+2),2)
            screen.blit(scaled,(r.x,r.y-14))
        else:
            pygame.draw.rect(screen,(70,185,245),r,border_radius=9); pygame.draw.rect(screen,(240,255,255),(r.x,r.y,r.w,6),border_radius=6)


def draw_hazards():
    for h in hazards:
        r=h.move(-int(camx),-int(camy)); pygame.draw.rect(screen,(255,90,35),r)
        for xx in range(r.left,r.right,18): pygame.draw.polygon(screen,(255,190,55),[(xx,r.top),(xx+9,r.top-13),(xx+18,r.top)])

while True:
    clock.tick(FPS)
    for event in pygame.event.get():
        if event.type==pygame.QUIT: pygame.quit(); sys.exit()
        if event.type==pygame.KEYDOWN:
            if state=='menu' and event.key in (pygame.K_RETURN,pygame.K_SPACE):state='playing'
            elif state in ('gameover','victory') and event.key in (pygame.K_RETURN,pygame.K_SPACE):lives=3;load_world(0);state='playing'
            elif state=='transition' and event.key in (pygame.K_RETURN,pygame.K_SPACE):load_world(transition_target_world);state='playing'
            elif state=='playing':
                if event.key==pygame.K_w:players[0].queue_jump()
                if event.key==pygame.K_UP:players[1].queue_jump()
                if event.key==pygame.K_ESCAPE:state='menu'
            elif event.key==pygame.K_ESCAPE:state='menu'
    if state=='playing':
        keys=pygame.key.get_pressed()
        if door_timer is None:
            for p in players:p.update(keys,platforms)
            # El poder dura todo el mundo de hielo y hasta la mitad del mundo volcánico.
            if world == 2:
                for p in players:
                    if p.has_power and p.rect.centery <= WORLD_H//2:
                        p.has_power=False
                        p.jump_force=-16.8
                        status_message='EL PODER DE SALTO HA TERMINADO'
                        status_message_until=pygame.time.get_ticks()+1800
            # Para activar el poder hay que permanecer 1 segundo sobre la base.
            for npc in npcs:
                if npc.power:
                    for p in players:
                        standing_on_power = (not p.has_power and p.grounded and p.vy >= 0 and
                            abs(p.rect.bottom-npc.platform_y) <= 8 and
                            p.rect.right > npc.x+8 and p.rect.left < npc.x+124)
                        if standing_on_power:
                            # Se mantiene sobre la plataforma original mientras carga;
                            # no se mueve ni se eleva artificialmente al tocar el NPC.
                            p.vx*=0.65
                            p.power_charge += 1
                            status_message='QUÉDATE 2 SEGUNDOS PARA ACTIVAR EL PODER'
                            status_message_until=pygame.time.get_ticks()+1200
                            if p.power_charge >= FPS * 2:
                                p.jump_force=-23.8  # altura aproximada del doble, ajustada a la gravedad
                                p.has_power=True
                                p.power_charge=0
                                status_message='¡PODER DE SALTO ACTIVADO!'
                                status_message_until=pygame.time.get_ticks()+2600
                        else:
                            p.power_charge=0
            # Enemigos: cada contacto devuelve SOLO a ese jugador tres plataformas.
            for p in players:
                if p.enemy_cooldown>0: p.enemy_cooldown-=1
                if p.enemy_cooldown==0 and any(p.rect.colliderect(e.rect) for e in enemies):
                    below=[pl for pl in platforms if pl.top >= p.rect.bottom-10]
                    below.sort(key=lambda pl: pl.top)
                    if below:
                        current=below[0]
                        # Selecciona el tercer escalón por debajo del jugador.
                        ordered=sorted(platforms,key=lambda pl:pl.top)
                        try: pos=ordered.index(current)
                        except ValueError: pos=0
                        target=ordered[min(pos+3,len(ordered)-1)]
                        p.rect.bottom=target.top
                        p.y=float(p.rect.y); p.vy=0; p.vx=0; p.x=float(p.rect.x)
                    p.enemy_cooldown=75
                    status_message='ELIMINADO'
                    status_message_until=pygame.time.get_ticks()+2200
            # If either player is hit by a level hazard or falls, both respawn together; lives are shared.
            lost=any(p.rect.colliderect(h) for p in players for h in hazards) or any(p.rect.top>WORLD_H+100 for p in players)
            if lost:
                lives-=1; reset_players()
                if lives<=0:state='gameover'
            # Both ghosts must enter the door, so neither gets left behind.
            if all(p.rect.colliderect(door.rect) for p in players):door_timer=pygame.time.get_ticks()
        elif pygame.time.get_ticks()-door_timer>=1100:
            if world<2:
                transition_target_world=world+1
                transition_timer=0
                state='transition'
                door_timer=None
            else:state='victory'
        # Zoom dinámico: si los jugadores se separan verticalmente, la cámara
        # se aleja para que ambos sigan visibles y puedan competir libremente.
        vertical_gap=abs(players[0].rect.centery-players[1].rect.centery)
        zoom=max(0.66,min(1.0,470.0/max(470.0,vertical_gap+120)))
        VIEW_W=int(SW/zoom); VIEW_H=int(SH/zoom)
        avgx=(players[0].rect.centerx+players[1].rect.centerx)//2; avgy=(players[0].rect.centery+players[1].rect.centery)//2
        tx=max(0,min(avgx-VIEW_W//2,WORLD_W-VIEW_W)); ty=max(0,min(avgy-VIEW_H//2,WORLD_H-VIEW_H))
        camx+=(tx-camx)*.18; camy+=(ty-camy)*.18
    if state=='playing':
        screen=pygame.Surface((VIEW_W,VIEW_H))
        draw_background(); draw_platforms(); draw_hazards(); door.draw(screen,int(camx),int(camy))
        for p in players:p.draw(screen,int(camx),int(camy))
        nearby_message = None
        for enemy in enemies:
            enemy.draw(screen,int(camx),int(camy))
        for npc in npcs:
            npc.draw(screen,int(camx),int(camy))
            if any(abs(p.rect.centerx-(npc.x+66))<190 and abs(p.rect.centery-(npc.platform_y-50))<150 for p in players):
                nearby_message = npc.message
        if nearby_message:
            msg=FONT.render(nearby_message,True,(255,255,255))
            box=pygame.Rect(0,0,min(SW-40,msg.get_width()+34),54)
            box.center=(VIEW_W//2,VIEW_H-82)
            pygame.draw.rect(screen,(20,25,65),box,border_radius=14)
            pygame.draw.rect(screen,(110,220,255),box,3,border_radius=14)
            screen.blit(msg,msg.get_rect(center=box.center))
        if status_message and pygame.time.get_ticks()<status_message_until:
            color=(255,105,115) if status_message=='ELIMINADO' else (255,240,100)
            draw_text(status_message,(VIEW_W//2,105),color,FONT,True)
        draw_text(world_data[world][0],(16,12),font=FONT); draw_text(f'VIDAS: {lives}',(16,44),font=FONT)
        draw_text('P1 ROJO: A/D + W      P2 ROSA: ←/→ + ↑      ESC: menú',(18,VIEW_H-29))
        if door_timer is not None:
            overlay=pygame.Surface((VIEW_W,VIEW_H),pygame.SRCALPHA); overlay.fill((10,10,35,160)); screen.blit(overlay,(0,0))
            draw_text('¡AMBOS EN LA PUERTA!',(VIEW_W//2,VIEW_H//2),(255,255,255),FONT,True)
        display.blit(pygame.transform.smoothscale(screen,(SW,SH)),(0,0))
        screen=display
    elif state=='transition':
        screen=display
        transition_timer += clock.get_time()/1000
        idx=min(transition_target_world,2)
        img=transition_images[idx] if transition_images else None
        if img: screen.blit(img,(0,0))
        else: screen.fill(world_data[idx][2])
        # Soft overlay and clear, game-like text
        shade=pygame.Surface((SW,SH),pygame.SRCALPHA); shade.fill((5,10,35,65)); screen.blit(shade,(0,0))
        draw_text('MUNDO '+str(transition_target_world+1),(SW//2,SH-105),(255,255,255),BIG,True)
        draw_text('¡Portal activado! Los dos jugadores avanzan.',(SW//2,SH-55),(255,245,160),FONT,True)
        draw_text('ENTER para continuar',(SW//2,SH-22),(255,255,255),SMALL,True)
        if transition_timer>=4.5:
            load_world(transition_target_world); state='playing'
    elif state=='menu':
        screen=display
        if cover:screen.blit(cover,(0,0))
        else:
            screen.fill((12,35,100));draw_text('PAC BOT',(SW//2,170),(120,220,255),BIG,True)
            draw_text('Parkour de Fantasmas',(SW//2,235),(255,255,255),FONT,True);draw_text('ENTER para jugar',(SW//2,420),(255,220,70),FONT,True)
        draw_text('ENTER: comenzar',(SW-180,SH-35),(255,255,255),SMALL)
    elif state=='gameover':
        screen=display
        screen.fill((25,10,40));draw_text('FIN DEL JUEGO',(SW//2,250),(255,130,130),BIG,True);draw_text('ENTER para reiniciar',(SW//2,340),font=FONT,center=True)
    elif state=='victory':
        screen=display
        if victory_image: screen.blit(victory_image,(0,0))
        else:
            screen.fill((15,25,75));draw_text('¡VICTORIA!',(SW//2,230),(255,230,100),BIG,True);draw_text('Completaron los 3 mundos',(SW//2,320),font=FONT,center=True)
        draw_text('ENTER para volver a jugar',(SW//2,SH-30),(255,255,255),SMALL,True)
    pygame.display.flip()
