// Conflict: Desert Storm — 2026 3D Remake Core Engine (Mission 1: Operation Desert Sabre)
(function () {
  const SQUAD_DEFS = [
    { id: 0, name: "BRADLEY", role: "قائد الفرقة", weapon: "M16A2", sound: "rifle", dmg: 30, rate: 0.13, mag: 30, spread: 0.014, color: 0xc2a878 },
    { id: 1, name: "FOLEY", role: "قناص", weapon: "M24 SNIPER", sound: "sniper", dmg: 95, rate: 0.85, mag: 10, spread: 0.002, color: 0xb09868, isSniper: true },
    { id: 2, name: "CONNORS", role: "رشاش ثقيل", weapon: "M249 SAW", sound: "lmg", dmg: 23, rate: 0.08, mag: 80, spread: 0.026, color: 0xa68d5c },
    { id: 3, name: "JONES", role: "متفجرات وإسعاف", weapon: "MP5SD", sound: "suppressed", dmg: 25, rate: 0.095, mag: 30, spread: 0.018, color: 0x9c8862 },
  ];

  let scene, camera, renderer, world;
  let squad = [];
  let enemies = [];
  let tracers = [];
  let particles = [];
  let activeIdx = 0;
  let squadOrder = "FOLLOW"; // FOLLOW | HOLD
  let fireMode = "FREE";     // FREE | HOLD_FIRE
  let c4Count = 2;
  let medkits = 4;
  let kills = 0;
  let startTime = performance.now();
  let missionState = "BRIEFING"; // BRIEFING | PLAYING | VICTORY | DEFEAT

  let yaw = 0;
  let pitch = -0.06;
  let isAiming = false;
  let isCrouching = false;
  let isPointerLocked = false;
  let mouseDown = false;
  let screenShake = 0;
  let keys = {};

  function showRadio(en, ar) {
    TacticalAudio.playRadioClick();
    const box = document.getElementById("radio-box");
    document.getElementById("radio-en").textContent = en;
    document.getElementById("radio-ar").textContent = ar;
    box.classList.add("show");
    clearTimeout(window._radioTimer);
    window._radioTimer = setTimeout(() => box.classList.remove("show"), 4800);
  }

  function createSoldierMesh(camoHex, isEnemy = false) {
    const g = new THREE.Group();
    const bodyMat = new THREE.MeshStandardMaterial({ color: isEnemy ? 0x5c5346 : camoHex, roughness: 0.85 });
    const vestMat = new THREE.MeshStandardMaterial({ color: isEnemy ? 0x3b352c : 0x4b533b, roughness: 0.8 });
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xd8a884, roughness: 0.7 });
    const gunMat = new THREE.MeshStandardMaterial({ color: 0x1e2228, roughness: 0.45, metalness: 0.7 });

    // Legs
    const legL = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.85, 0.24), bodyMat);
    legL.position.set(-0.14, 0.42, 0);
    legL.castShadow = true;
    const legR = legL.clone();
    legR.position.x = 0.14;
    g.add(legL, legR);

    // Torso & Vest
    const torso = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.72, 0.34), vestMat);
    torso.position.y = 1.2;
    torso.castShadow = true;
    g.add(torso);

    // Head & Helmet
    const head = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.3, 0.3), skinMat);
    head.position.y = 1.72;
    head.castShadow = true;
    g.add(head);

    const helmet = new THREE.Mesh(
      new THREE.SphereGeometry(0.21, 10, 8, 0, Math.PI * 2, 0, Math.PI * 0.6),
      new THREE.MeshStandardMaterial({ color: isEnemy ? 0x423a30 : 0x8f7a52, roughness: 0.7 })
    );
    helmet.position.y = 1.78;
    helmet.castShadow = true;
    g.add(helmet);

    // Weapon
    const gun = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.14, 0.95), gunMat);
    gun.position.set(0.26, 1.24, -0.45);
    gun.castShadow = true;
    g.add(gun);

    // Muzzle flash light (off by default)
    const flash = new THREE.PointLight(0xffb84d, 0, 7);
    flash.position.set(0.26, 1.28, -1.0);
    g.add(flash);

    g.userData = { legL, legR, flash, torso, head };
    return g;
  }

  function resolveCollisions(pos, radius = 0.55) {
    pos.x = Math.max(-155, Math.min(155, pos.x));
    pos.z = Math.max(-155, Math.min(155, pos.z));
    for (const c of world.colliders) {
      if (pos.x + radius > c.minX && pos.x - radius < c.maxX &&
          pos.z + radius > c.minZ && pos.z - radius < c.maxZ) {
        const dx1 = Math.abs((pos.x + radius) - c.minX);
        const dx2 = Math.abs(c.maxX - (pos.x - radius));
        const dz1 = Math.abs((pos.z + radius) - c.minZ);
        const dz2 = Math.abs(c.maxZ - (pos.z - radius));
        const m = Math.min(dx1, dx2, dz1, dz2);
        if (m === dx1) pos.x = c.minX - radius;
        else if (m === dx2) pos.x = c.maxX + radius;
        else if (m === dz1) pos.z = c.minZ - radius;
        else pos.z = c.maxZ + radius;
      }
    }
    pos.y = world.getTerrainHeight(pos.x, pos.z);
  }

  function spawnParticles(pos, colorHex, count = 12, speed = 7) {
    const geo = new THREE.BoxGeometry(0.18, 0.18, 0.18);
    const mat = new THREE.MeshBasicMaterial({ color: colorHex });
    for (let i = 0; i < count; i++) {
      const m = new THREE.Mesh(geo, mat);
      m.position.copy(pos);
      scene.add(m);
      particles.push({
        mesh: m,
        vel: new THREE.Vector3(
          (Math.random() - 0.5) * speed,
          Math.random() * speed * 0.9 + 1.5,
          (Math.random() - 0.5) * speed
        ),
        life: 0.45 + Math.random() * 0.55,
      });
    }
  }

  function spawnExplosion(pos, radius = 12) {
    const player = squad[activeIdx];
    const dist = player ? player.pos.distanceTo(pos) : 0;
    TacticalAudio.playExplosion(dist);
    screenShake = Math.max(screenShake, Math.min(1.0, 14 / (dist + 6)));

    spawnParticles(pos, 0xff7b29, 32, 16);
    spawnParticles(pos, 0xffd166, 20, 12);
    spawnParticles(pos, 0x2b2b2b, 24, 9);

    const light = new THREE.PointLight(0xff6b1a, 8, 40);
    light.position.copy(pos).add(new THREE.Vector3(0, 2, 0));
    scene.add(light);
    setTimeout(() => scene.remove(light), 220);

    // Damage nearby enemies
    for (const e of enemies) {
      if (e.dead) continue;
      const d = e.pos.distanceTo(pos);
      if (d < radius) {
        damageEnemy(e, 140 * (1 - d / radius));
      }
    }
  }

  function fireShot(shooter, dir, isPlayerTeam) {
    const origin = shooter.pos.clone().add(new THREE.Vector3(0, 1.38, 0));
    const end = origin.clone().add(dir.clone().multiplyScalar(140));

    // Visual tracer beam
    const geom = new THREE.BufferGeometry().setFromPoints([origin, origin.clone().add(dir.clone().multiplyScalar(12))]);
    const mat = new THREE.LineBasicMaterial({ color: isPlayerTeam ? 0xffe082 : 0xff6b6b });
    const line = new THREE.Line(geom, mat);
    scene.add(line);
    tracers.push({ line, dir: dir.clone(), speed: 170, life: 0.35 });

    // Muzzle flash
    if (shooter.mesh && shooter.mesh.userData.flash) {
      shooter.mesh.userData.flash.intensity = 4.0;
      setTimeout(() => { if (shooter.mesh) shooter.mesh.userData.flash.intensity = 0; }, 55);
    }

    const activePos = squad[activeIdx].pos;
    TacticalAudio.playGunshot(shooter.sound || "rifle", shooter.pos.distanceTo(activePos));

    // Raycast hit check against targets & explosive barrels
    const ray = new THREE.Ray(origin, dir);
    let bestDist = 140;
    let hitTarget = null;
    let hitType = null;

    if (isPlayerTeam) {
      for (const e of enemies) {
        if (e.dead) continue;
        const center = e.pos.clone().add(new THREE.Vector3(0, 1.05, 0));
        const sphere = new THREE.Sphere(center, 0.72);
        const pt = new THREE.Vector3();
        if (ray.intersectSphere(sphere, pt)) {
          const d = origin.distanceTo(pt);
          if (d < bestDist) { bestDist = d; hitTarget = e; hitType = "enemy"; }
        }
      }
      for (const b of world.barrels) {
        if (b.exploded) continue;
        const sphere = new THREE.Sphere(b.pos, 0.85);
        const pt = new THREE.Vector3();
        if (ray.intersectSphere(sphere, pt)) {
          const d = origin.distanceTo(pt);
          if (d < bestDist) { bestDist = d; hitTarget = b; hitType = "barrel"; }
        }
      }
    } else {
      for (const s of squad) {
        if (s.dead) continue;
        const center = s.pos.clone().add(new THREE.Vector3(0, 1.0, 0));
        const sphere = new THREE.Sphere(center, 0.65);
        const pt = new THREE.Vector3();
        if (ray.intersectSphere(sphere, pt)) {
          const d = origin.distanceTo(pt);
          if (d < bestDist) { bestDist = d; hitTarget = s; hitType = "squad"; }
        }
      }
    }

    const hitPos = origin.clone().add(dir.clone().multiplyScalar(bestDist));
    if (hitType === "enemy") {
      damageEnemy(hitTarget, shooter.dmg || 25);
      spawnParticles(hitPos, 0xe63946, 7, 5);
      if (shooter === squad[activeIdx]) {
        TacticalAudio.playHitmarker();
        const hm = document.getElementById("hitmarker");
        hm.classList.add("show");
        setTimeout(() => hm.classList.remove("show"), 110);
      }
    } else if (hitType === "barrel") {
      hitTarget.hp -= (shooter.dmg || 25);
      spawnParticles(hitPos, 0xffaa33, 6, 5);
      if (hitTarget.hp <= 0 && !hitTarget.exploded) {
        hitTarget.exploded = true;
        scene.remove(hitTarget.mesh);
        spawnExplosion(hitTarget.pos, 11);
      }
    } else if (hitType === "squad") {
      damageSquadMember(hitTarget, 11);
      spawnParticles(hitPos, 0xe63946, 5, 4);
    } else {
      spawnParticles(hitPos, 0xd8b480, 4, 3);
    }
  }

  function damageEnemy(e, dmg) {
    if (e.dead) return;
    e.hp -= dmg;
    if (e.hp <= 0) {
      e.dead = true;
      kills++;
      e.mesh.rotation.x = -Math.PI / 2;
      e.mesh.position.y += 0.2;
      if (kills === 1) {
        showRadio("Tango down! Stay sharp, squad!", "تم إسقاط هدف معادٍ! ابقوا متيقظين يا فرقة!");
      }
    }
  }

  function damageSquadMember(s, dmg) {
    if (s.dead) return;
    s.hp = Math.max(0, s.hp - dmg);
    if (s === squad[activeIdx]) {
      const vig = document.getElementById("dmg-vignette");
      vig.classList.add("show");
      setTimeout(() => vig.classList.remove("show"), 260);
    }
    if (s.hp <= 0) {
      s.dead = true;
      s.mesh.rotation.x = -Math.PI / 2;
      showRadio(`${s.name} is down!`, `الجندي ${s.name} سقط في المعركة!`);
      const alive = squad.findIndex(m => !m.dead);
      if (alive === -1) {
        endMission(false);
      } else if (s === squad[activeIdx]) {
        switchSoldier(alive);
      }
    }
  }

  function switchSoldier(idx) {
    if (idx < 0 || idx >= squad.length || squad[idx].dead) return;
    activeIdx = idx;
    const s = squad[activeIdx];
    isAiming = false;
    document.getElementById("sniper-scope").classList.remove("show");
    showRadio(`${s.name} taking point!`, `${s.name} (${s.role}) يتولى القيادة الآن!`);
    updateHUD();
  }

  function handleInteract() {
    const p = squad[activeIdx];
    const obj = world.objectives;

    // 1. Heal injured nearby squadmate or self
    const injured = squad.find(s => !s.dead && s.hp < 85 && s.pos.distanceTo(p.pos) < 5.5);
    if (injured && medkits > 0) {
      medkits--;
      injured.hp = 100;
      TacticalAudio.playBeep(660);
      showRadio(`Medkit applied to ${injured.name}. Back in the fight!`, `تم إسعاف ${injured.name} — جاهز للقتال!`);
      updateHUD();
      return;
    }

    // 2. Plant C4 on Radar
    if (!obj.radar.done && !obj.radar.planted && p.pos.distanceTo(obj.radar.pos) < 7.5 && c4Count > 0) {
      c4Count--;
      obj.radar.planted = true;
      obj.radar.timer = 5.0;
      TacticalAudio.playBeep(1100);
      showRadio("C4 planted on Radar Dish! Clear the blast zone — 5 seconds!", "تم زرع C4 على الرادار! ابتعدوا عن الانفجار — 5 ثوانٍ!");
      return;
    }

    // 3. Plant C4 on Bridge / Tank
    if (!obj.bridge.done && !obj.bridge.planted && p.pos.distanceTo(obj.bridge.pos) < 9.5 && c4Count > 0) {
      c4Count--;
      obj.bridge.planted = true;
      obj.bridge.timer = 5.0;
      TacticalAudio.playBeep(1100);
      showRadio("C4 planted on Bridge & Armor! Fall back — 5 seconds!", "تم زرع C4 على الجسر والدبابة! تراجعوا — 5 ثوانٍ!");
      return;
    }
  }

  function initEntities() {
    // Spawn 4-man squad at Insertion Ridge
    const spawnOffsets = [
      [0, 28], [-3.2, 30], [3.2, 30], [0, 32.5]
    ];
    squad = SQUAD_DEFS.map((def, i) => {
      const [sx, sz] = spawnOffsets[i];
      const pos = new THREE.Vector3(sx, world.getTerrainHeight(sx, sz), sz);
      const mesh = createSoldierMesh(def.color, false);
      mesh.position.copy(pos);
      scene.add(mesh);
      return {
        ...def,
        pos,
        mesh,
        hp: 100,
        ammo: def.mag,
        reloading: false,
        cooldown: 0,
        dead: false,
        walkPhase: 0,
      };
    });

    // Spawn 14 Hostile Forces across Outpost Alpha, Bridge Checkpoint & Patrols
    const enemySpawns = [
      // Outpost Alpha defenders
      [-6, -29], [5, -29], [0, -37], [-12, -35], [10, -38], [14, -30],
      // Mid-valley patrol
      [16, -64], [-10, -68], [22, -82],
      // Bridge & Tank defenders
      [24, -95], [36, -96], [30, -112], [35, -115],
      // Extraction ambush guard
      [-22, -118]
    ];
    enemies = enemySpawns.map(([ex, ez], idx) => {
      const pos = new THREE.Vector3(ex, world.getTerrainHeight(ex, ez), ez);
      const mesh = createSoldierMesh(0x554c40, true);
      mesh.position.copy(pos);
      scene.add(mesh);
      return {
        id: idx,
        pos,
        home: pos.clone(),
        mesh,
        hp: 80,
        cooldown: 0.8 + Math.random() * 1.2,
        dead: false,
        alerted: false,
        walkPhase: Math.random() * 6,
      };
    });
  }

  function updatePlayer(dt) {
    const p = squad[activeIdx];
    if (!p || p.dead) return;

    const forward = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw));
    const right = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw));
    const move = new THREE.Vector3();

    if (keys["KeyW"]) move.add(forward);
    if (keys["KeyS"]) move.sub(forward);
    if (keys["KeyD"]) move.add(right);
    if (keys["KeyA"]) move.sub(right);

    const speed = isCrouching ? 4.2 : (keys["ShiftLeft"] && !isAiming ? 11.2 : 7.4);
    if (move.lengthSq() > 0) {
      move.normalize().multiplyScalar(speed * dt);
      p.pos.add(move);
      resolveCollisions(p.pos);
      p.walkPhase += dt * (speed * 1.15);
      p.mesh.userData.legL.rotation.x = Math.sin(p.walkPhase) * 0.55;
      p.mesh.userData.legR.rotation.x = -Math.sin(p.walkPhase) * 0.55;
    } else {
      p.mesh.userData.legL.rotation.x *= 0.85;
      p.mesh.userData.legR.rotation.x *= 0.85;
    }

    p.mesh.position.copy(p.pos);
    p.mesh.position.y += isCrouching ? -0.25 : 0;
    p.mesh.rotation.y = yaw;
    p.mesh.visible = !(isAiming && p.isSniper);

    // Firing
    p.cooldown = Math.max(0, p.cooldown - dt);
    if (mouseDown && isPointerLocked && p.cooldown <= 0 && !p.reloading) {
      if (p.ammo > 0) {
        p.ammo--;
        p.cooldown = p.rate;
        const aimDir = new THREE.Vector3(0, 0, -1).applyEuler(new THREE.Euler(pitch, yaw, 0, "YXZ"));
        const sp = p.spread * (isAiming ? 0.35 : 1.0) * (isCrouching ? 0.65 : 1.0);
        aimDir.x += (Math.random() - 0.5) * sp;
        aimDir.y += (Math.random() - 0.5) * sp;
        aimDir.z += (Math.random() - 0.5) * sp;
        aimDir.normalize();
        fireShot(p, aimDir, true);
        pitch = Math.min(0.85, pitch + (p.isSniper ? 0.035 : 0.008));
      } else {
        triggerReload(p);
      }
    }

    // Smooth Over-the-Shoulder or Sniper Camera
    const targetFov = isAiming ? (p.isSniper ? 20 : 48) : 68;
    camera.fov += (targetFov - camera.fov) * Math.min(1, dt * 12);
    camera.updateProjectionMatrix();

    const eyeH = isCrouching ? 1.35 : 1.72;
    const camOffset = isAiming && p.isSniper
      ? new THREE.Vector3(0, eyeH, -0.25)
      : (isAiming ? new THREE.Vector3(0.65, eyeH + 0.15, 2.2) : new THREE.Vector3(0.85, eyeH + 0.45, 4.2));

    camOffset.applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw);
    const camPos = p.pos.clone().add(camOffset);
    camPos.y = Math.max(world.getTerrainHeight(camPos.x, camPos.z) + 0.5, camPos.y);

    if (screenShake > 0) {
      camPos.x += (Math.random() - 0.5) * screenShake * 0.45;
      camPos.y += (Math.random() - 0.5) * screenShake * 0.45;
      screenShake = Math.max(0, screenShake - dt * 2.2);
    }

    camera.position.copy(camPos);
    const lookTarget = p.pos.clone().add(new THREE.Vector3(0, eyeH, 0)).add(
      new THREE.Vector3(0, 0, -40).applyEuler(new THREE.Euler(pitch, yaw, 0, "YXZ"))
    );
    camera.lookAt(lookTarget);
  }

  function triggerReload(s) {
    if (s.reloading || s.ammo === s.mag) return;
    s.reloading = true;
    TacticalAudio.playReload();
    setTimeout(() => {
      s.ammo = s.mag;
      s.reloading = false;
    }, 1100);
  }

  function updateSquadAI(dt) {
    const leader = squad[activeIdx];
    const wedge = [
      new THREE.Vector3(-3.2, 0, 3.2),
      new THREE.Vector3(3.2, 0, 3.2),
      new THREE.Vector3(-5.2, 0, 5.8),
      new THREE.Vector3(5.2, 0, 5.8),
    ];

    squad.forEach((s, i) => {
      if (i === activeIdx || s.dead) return;
      s.cooldown = Math.max(0, s.cooldown - dt);

      // Follow formation
      if (squadOrder === "FOLLOW" && leader && !leader.dead) {
        const slot = wedge[i].clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), yaw);
        const dest = leader.pos.clone().add(slot);
        const diff = dest.clone().sub(s.pos);
        diff.y = 0;
        if (diff.length() > 1.8) {
          diff.normalize().multiplyScalar(7.6 * dt);
          s.pos.add(diff);
          resolveCollisions(s.pos);
          s.mesh.rotation.y = Math.atan2(-diff.x, -diff.z);
          s.walkPhase += dt * 8;
          s.mesh.userData.legL.rotation.x = Math.sin(s.walkPhase) * 0.5;
          s.mesh.userData.legR.rotation.x = -Math.sin(s.walkPhase) * 0.5;
        }
      }

      // Engage nearest visible enemy if Fire at Will
      if (fireMode === "FREE") {
        let nearest = null, bestD = 55;
        for (const e of enemies) {
          if (e.dead) continue;
          const d = s.pos.distanceTo(e.pos);
          if (d < bestD) { bestD = d; nearest = e; }
        }
        if (nearest) {
          const toE = nearest.pos.clone().sub(s.pos);
          s.mesh.rotation.y = Math.atan2(-toE.x, -toE.z);
          if (s.cooldown <= 0) {
            s.cooldown = s.rate * 2.6 + Math.random() * 0.4;
            const dir = toE.clone().add(new THREE.Vector3(0, 0.2, 0)).normalize();
            dir.x += (Math.random() - 0.5) * 0.055;
            dir.y += (Math.random() - 0.5) * 0.055;
            dir.normalize();
            fireShot(s, dir, true);
          }
        }
      }

      s.mesh.position.copy(s.pos);
    });
  }

  function updateEnemies(dt) {
    for (const e of enemies) {
      if (e.dead) continue;
      e.cooldown = Math.max(0, e.cooldown - dt);

      // Find nearest alive squad member
      let target = null, bestD = 62;
      for (const s of squad) {
        if (s.dead) continue;
        const d = e.pos.distanceTo(s.pos);
        if (d < bestD) { bestD = d; target = s; }
      }

      if (target) {
        e.alerted = true;
        const toT = target.pos.clone().sub(e.pos);
        e.mesh.rotation.y = Math.atan2(-toT.x, -toT.z);

        // Advance slightly if far
        if (bestD > 24 && bestD < 56) {
          const step = toT.clone().setY(0).normalize().multiplyScalar(3.4 * dt);
          e.pos.add(step);
          resolveCollisions(e.pos);
          e.walkPhase += dt * 5;
          e.mesh.userData.legL.rotation.x = Math.sin(e.walkPhase) * 0.45;
          e.mesh.userData.legR.rotation.x = -Math.sin(e.walkPhase) * 0.45;
        }

        if (e.cooldown <= 0 && bestD < 56) {
          e.cooldown = 1.05 + Math.random() * 0.9;
          const dir = toT.clone().normalize();
          dir.x += (Math.random() - 0.5) * 0.095;
          dir.y += (Math.random() - 0.5) * 0.085;
          dir.normalize();
          fireShot(e, dir, false);
        }
      }
      e.mesh.position.copy(e.pos);
    }
  }

  function updateObjectives(dt) {
    const obj = world.objectives;
    const p = squad[activeIdx];

    // Rotate radar dish until destroyed
    if (!obj.radar.done && world.dynamicProps.radarDish) {
      world.dynamicProps.radarDish.rotation.y += dt * 0.85;
    }

    // Radar C4 countdown
    if (obj.radar.planted && !obj.radar.done) {
      const prevSec = Math.ceil(obj.radar.timer);
      obj.radar.timer -= dt;
      if (Math.ceil(obj.radar.timer) < prevSec && obj.radar.timer > 0) TacticalAudio.playBeep(1200);
      if (obj.radar.timer <= 0) {
        obj.radar.done = true;
        spawnExplosion(obj.radar.pos, 15);
        scene.remove(world.dynamicProps.radarGroup);
        showRadio("Radar Dish destroyed! Move to the Bridge and eliminate the armor!", "تم تدمير الرادار! تقدموا نحو الجسر لتفجير الدبابة!");
      }
    }

    // Bridge C4 countdown
    if (obj.bridge.planted && !obj.bridge.done) {
      const prevSec = Math.ceil(obj.bridge.timer);
      obj.bridge.timer -= dt;
      if (Math.ceil(obj.bridge.timer) < prevSec && obj.bridge.timer > 0) TacticalAudio.playBeep(1200);
      if (obj.bridge.timer <= 0) {
        obj.bridge.done = true;
        spawnExplosion(obj.bridge.pos, 18);
        scene.remove(world.dynamicProps.tank);
        showRadio("Bridge armor neutralized! Proceed to Extraction Zone LZ Bravo!", "تم تدمير الدبابة والجسر! توجهوا الآن إلى نقطة الإخلاء الخضراء!");
      }
    }

    // Extraction check
    if (obj.radar.done && obj.bridge.done && !obj.extract.done && p && !p.dead) {
      if (p.pos.distanceTo(obj.extract.pos) < 7.5) {
        obj.extract.done = true;
        endMission(true);
      }
    }

    // Context prompt (E)
    const prompt = document.getElementById("interact-prompt");
    let promptTxt = "";
    const injured = squad.find(s => !s.dead && s.hp < 85 && s.pos.distanceTo(p.pos) < 5.5);
    if (injured && medkits > 0) {
      promptTxt = `[E] إسعاف ${injured.name} (Medkit)`;
    } else if (!obj.radar.done && !obj.radar.planted && p.pos.distanceTo(obj.radar.pos) < 7.5) {
      promptTxt = "[E] زرع متفجرات C4 على الرادار";
    } else if (!obj.bridge.done && !obj.bridge.planted && p.pos.distanceTo(obj.bridge.pos) < 9.5) {
      promptTxt = "[E] زرع متفجرات C4 على الجسر والدبابة";
    }
    prompt.textContent = promptTxt;
    prompt.classList.toggle("show", !!promptTxt);
  }

  function endMission(victory) {
    missionState = victory ? "VICTORY" : "DEFEAT";
    if (document.pointerLockElement) document.exitPointerLock();
    const sec = Math.floor((performance.now() - startTime) / 1000);
    const alive = squad.filter(s => !s.dead).length;
    document.getElementById("end-title").textContent = victory ? "اكتملت المهمة بنجاح!" : "فشلت المهمة — سقطت الفرقة";
    document.getElementById("end-title").style.color = victory ? "#34d399" : "#f87171";
    document.getElementById("end-stats").innerHTML =
      `الأعداء الذين تم تحييدهم: <strong>${kills}</strong> &nbsp;•&nbsp; الناجون من الفرقة: <strong>${alive}/4</strong> &nbsp;•&nbsp; الزمن: <strong>${Math.floor(sec/60)}:${String(sec%60).padStart(2,"0")}</strong>`;
    document.getElementById("end-overlay").classList.add("show");
  }

  function updateHUD() {
    const p = squad[activeIdx];
    if (!p) return;

    document.getElementById("hud-weapon").textContent = p.weapon;
    document.getElementById("hud-ammo").textContent = p.reloading ? "RELOADING..." : `${p.ammo} / ∞`;
    document.getElementById("hud-gear").textContent = `C4: ${c4Count}  •  MEDKITS: ${medkits}  •  ${isCrouching ? "CROUCH" : "STAND"}`;
    document.getElementById("hud-order").textContent =
      `الأمر: ${squadOrder === "FOLLOW" ? "اتبعني (F)" : "اثبت (H)"}  |  ${fireMode === "FREE" ? "أطلق النار بحرية (G)" : "أوقف النار (G)"}`;

    // Squad cards
    squad.forEach((s, i) => {
      const card = document.getElementById("sq-" + i);
      if (!card) return;
      card.classList.toggle("active", i === activeIdx);
      card.classList.toggle("dead", s.dead);
      card.querySelector(".sq-hp-fill").style.width = `${s.hp}%`;
      card.querySelector(".sq-hp-fill").style.background = s.hp > 50 ? "#34d399" : (s.hp > 25 ? "#f59e0b" : "#ef4444");
    });

    // Current Objective banner
    const obj = world.objectives;
    let objTxt = "";
    let targetPos = null;
    if (!obj.radar.done) {
      objTxt = obj.radar.planted ? `ابتعد عن الرادار! (${Math.ceil(obj.radar.timer)}s)` : "الهدف 1: دمّر رادار الاتصالات في المعسكر ألفا (زرع C4)";
      targetPos = obj.radar.pos;
    } else if (!obj.bridge.done) {
      objTxt = obj.bridge.planted ? `ابتعد عن الجسر! (${Math.ceil(obj.bridge.timer)}s)` : "الهدف 2: دمّر الجسر والدبابة المعادية (زرع C4)";
      targetPos = obj.bridge.pos;
    } else {
      objTxt = "الهدف 3: توجه إلى نقطة الإخلاء الخضراء (LZ Bravo)";
      targetPos = obj.extract.pos;
    }
    const dist = Math.round(p.pos.distanceTo(targetPos));
    document.getElementById("hud-objective").textContent = `${objTxt}  —  ${dist}m`;

    // Mini-Radar Canvas
    drawRadar(p, targetPos);
  }

  function drawRadar(player, objPos) {
    const c = document.getElementById("radar-canvas");
    const ctx = c.getContext("2d");
    const r = c.width / 2;
    ctx.clearRect(0, 0, c.width, c.height);

    // Radar rings
    ctx.strokeStyle = "rgba(235, 181, 78, 0.22)";
    ctx.lineWidth = 1;
    [r * 0.35, r * 0.68, r * 0.96].forEach(rad => {
      ctx.beginPath(); ctx.arc(r, r, rad, 0, Math.PI * 2); ctx.stroke();
    });

    const scale = 0.82;
    function toRadar(worldPos) {
      const dx = worldPos.x - player.pos.x;
      const dz = worldPos.z - player.pos.z;
      const cos = Math.cos(-yaw);
      const sin = Math.sin(-yaw);
      const rx = (dx * cos - dz * sin) * scale;
      const ry = (dx * sin + dz * cos) * scale;
      const d = Math.hypot(rx, ry);
      const maxR = r - 6;
      const clamped = d > maxR ? maxR / d : 1;
      return [r + rx * clamped, r + ry * clamped];
    }

    // Objective diamond
    if (objPos) {
      const [ox, oy] = toRadar(objPos);
      ctx.fillStyle = "#ffd275";
      ctx.fillRect(ox - 4, oy - 4, 8, 8);
    }

    // Enemies
    ctx.fillStyle = "#ef4444";
    for (const e of enemies) {
      if (e.dead) continue;
      if (player.pos.distanceTo(e.pos) > 85) continue;
      const [ex, ey] = toRadar(e.pos);
      ctx.beginPath(); ctx.arc(ex, ey, 3, 0, Math.PI * 2); ctx.fill();
    }

    // Squadmates
    ctx.fillStyle = "#34d399";
    squad.forEach((s, i) => {
      if (s.dead || i === activeIdx) return;
      const [sx, sy] = toRadar(s.pos);
      ctx.beginPath(); ctx.arc(sx, sy, 3.2, 0, Math.PI * 2); ctx.fill();
    });

    // Player arrow at center
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.moveTo(r, r - 6);
    ctx.lineTo(r - 4, r + 5);
    ctx.lineTo(r + 4, r + 5);
    ctx.closePath();
    ctx.fill();
  }

  function animate(prevTime) {
    requestAnimationFrame((now) => {
      const dt = Math.min(0.05, (now - prevTime) / 1000);

      // Move dust particles gently
      if (world.dynamicProps.dustPoints) {
        const arr = world.dynamicProps.dustPoints.geometry.attributes.position.array;
        for (let i = 0; i < arr.length; i += 3) {
          arr[i] += dt * 3.5;
          if (arr[i] > 120) arr[i] = -120;
        }
        world.dynamicProps.dustPoints.geometry.attributes.position.needsUpdate = true;
      }

      if (missionState === "PLAYING") {
        updatePlayer(dt);
        updateSquadAI(dt);
        updateEnemies(dt);
        updateObjectives(dt);
        updateHUD();
      }

      // Update tracers
      for (let i = tracers.length - 1; i >= 0; i--) {
        const t = tracers[i];
        t.line.position.addScaledVector(t.dir, t.speed * dt);
        t.life -= dt;
        if (t.life <= 0) { scene.remove(t.line); tracers.splice(i, 1); }
      }

      // Update particles
      for (let i = particles.length - 1; i >= 0; i--) {
        const pt = particles[i];
        pt.vel.y -= 18 * dt;
        pt.mesh.position.addScaledVector(pt.vel, dt);
        pt.life -= dt;
        if (pt.life <= 0) { scene.remove(pt.mesh); particles.splice(i, 1); }
      }

      renderer.render(scene, camera);
      animate(now);
    });
  }

  function init() {
    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(68, window.innerWidth / window.innerHeight, 0.15, 360);

    renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    document.body.appendChild(renderer.domElement);

    world = DesertWorld.build(scene);
    initEntities();
    updateHUD();

    // Events
    window.addEventListener("resize", () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    });

    document.addEventListener("pointerlockchange", () => {
      isPointerLocked = document.pointerLockElement === renderer.domElement;
      document.getElementById("pause-hint").style.display =
        (!isPointerLocked && missionState === "PLAYING") ? "flex" : "none";
    });

    document.addEventListener("mousemove", (e) => {
      if (!isPointerLocked || missionState !== "PLAYING") return;
      const sens = isAiming ? (squad[activeIdx].isSniper ? 0.0008 : 0.0014) : 0.0022;
      yaw -= e.movementX * sens;
      pitch = Math.max(-0.75, Math.min(0.75, pitch - e.movementY * sens));
    });

    document.addEventListener("mousedown", (e) => {
      if (missionState !== "PLAYING") return;
      if (!isPointerLocked) {
        renderer.domElement.requestPointerLock();
        return;
      }
      if (e.button === 0) mouseDown = true;
      if (e.button === 2) {
        isAiming = !isAiming;
        document.getElementById("sniper-scope").classList.toggle("show", isAiming && squad[activeIdx].isSniper);
      }
    });

    document.addEventListener("mouseup", (e) => {
      if (e.button === 0) mouseDown = false;
    });
    document.addEventListener("contextmenu", (e) => e.preventDefault());

    document.addEventListener("keydown", (e) => {
      keys[e.code] = true;
      if (missionState !== "PLAYING") return;
      if (e.code === "Digit1") switchSoldier(0);
      if (e.code === "Digit2") switchSoldier(1);
      if (e.code === "Digit3") switchSoldier(2);
      if (e.code === "Digit4") switchSoldier(3);
      if (e.code === "KeyX") switchSoldier((activeIdx + 1) % 4);
      if (e.code === "KeyZ") switchSoldier((activeIdx + 3) % 4);
      if (e.code === "KeyC") isCrouching = !isCrouching;
      if (e.code === "KeyR") triggerReload(squad[activeIdx]);
      if (e.code === "KeyE") handleInteract();
      if (e.code === "KeyF") {
        squadOrder = "FOLLOW";
        showRadio("Squad, form up and follow me!", "يا فرقة، شكّلوا الصف واتبعوني!");
      }
      if (e.code === "KeyH") {
        squadOrder = "HOLD";
        showRadio("Squad, hold your positions and cover!", "يا فرقة، اثبتوا في مواقعكم ووفّروا التغطية!");
      }
      if (e.code === "KeyG") {
        fireMode = fireMode === "FREE" ? "HOLD_FIRE" : "FREE";
        showRadio(
          fireMode === "FREE" ? "Weapons free — engage hostiles!" : "Hold your fire — stay stealthy!",
          fireMode === "FREE" ? "أطلقوا النار بحرية — اشتبكوا مع الأعداء!" : "أوقفوا إطلاق النار — التزموا بالتخفّي!"
        );
      }
    });

    document.addEventListener("keyup", (e) => { keys[e.code] = false; });

    // Start Mission Button
    document.getElementById("btn-start-mission").addEventListener("click", () => {
      TacticalAudio.ensure();
      missionState = "PLAYING";
      startTime = performance.now();
      document.getElementById("briefing-overlay").style.display = "none";
      renderer.domElement.requestPointerLock();
      showRadio(
        "Operation Desert Sabre is live. Destroy the Radar Dish and Bridge Armor, then extract at LZ Bravo!",
        "انطلقت عملية سيف الصحراء! دمّروا الرادار والدبابة على الجسر ثم توجّهوا لنقطة الإخلاء!"
      );
    });

    animate(performance.now());
  }

  window.addEventListener("DOMContentLoaded", init);
})();
