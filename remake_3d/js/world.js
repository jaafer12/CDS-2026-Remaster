// 3D PBR Desert World Builder for Mission 1: Operation Desert Sabre
window.DesertWorld = (function () {
  function makeCanvasTexture(size, drawFn, repeatX = 1, repeatY = 1) {
    const c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    const ctx = c.getContext("2d");
    drawFn(ctx, size);
    const tex = new THREE.CanvasTexture(c);
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeatX, repeatY);
    tex.anisotropy = 8;
    return tex;
  }

  function createTextures() {
    const sand = makeCanvasTexture(512, (ctx, s) => {
      ctx.fillStyle = "#c8a26d";
      ctx.fillRect(0, 0, s, s);
      // Wind ripples
      for (let y = 0; y < s; y += 6) {
        ctx.fillStyle = `rgba(155, 115, 65, ${0.09 + 0.06 * Math.sin(y * 0.12)})`;
        ctx.fillRect(0, y, s, 3);
      }
      // Sand grain speckles
      for (let i = 0; i < 6000; i++) {
        const x = Math.random() * s;
        const y = Math.random() * s;
        ctx.fillStyle = Math.random() > 0.5 ? "rgba(245,220,175,0.22)" : "rgba(110,80,45,0.22)";
        ctx.fillRect(x, y, 2, 2);
      }
    }, 28, 28);

    const concrete = makeCanvasTexture(256, (ctx, s) => {
      ctx.fillStyle = "#a89882";
      ctx.fillRect(0, 0, s, s);
      for (let i = 0; i < 2500; i++) {
        ctx.fillStyle = Math.random() > 0.5 ? "rgba(255,245,230,0.08)" : "rgba(60,50,40,0.12)";
        ctx.fillRect(Math.random() * s, Math.random() * s, 3, 3);
      }
      ctx.strokeStyle = "rgba(65,55,45,0.28)";
      ctx.lineWidth = 2;
      for (let y = 32; y < s; y += 32) {
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(s, y); ctx.stroke();
      }
    }, 2, 2);

    const crate = makeCanvasTexture(128, (ctx, s) => {
      ctx.fillStyle = "#6e5c3e";
      ctx.fillRect(0, 0, s, s);
      ctx.strokeStyle = "#3f3320";
      ctx.lineWidth = 8;
      ctx.strokeRect(4, 4, s - 8, s - 8);
      ctx.beginPath(); ctx.moveTo(8, 8); ctx.lineTo(s - 8, s - 8); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(s - 8, 8); ctx.lineTo(8, s - 8); ctx.stroke();
    }, 1, 1);

    const sandbag = makeCanvasTexture(128, (ctx, s) => {
      ctx.fillStyle = "#b59d72";
      ctx.fillRect(0, 0, s, s);
      ctx.strokeStyle = "rgba(70,55,35,0.45)";
      ctx.lineWidth = 3;
      for (let y = 0; y < s; y += 24) {
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(s, y); ctx.stroke();
      }
    }, 2, 1);

    return { sand, concrete, crate, sandbag };
  }

  // Smooth deterministic desert dune elevation function
  function getTerrainHeight(x, z) {
    // Flatten outpost & bridge zones slightly for clean architecture
    const dOutpost = Math.hypot(x - 0, z - (-42));
    const dBridge = Math.hypot(x - 32, z - (-105));
    const dSpawn = Math.hypot(x - 0, z - 28);
    const dExtract = Math.hypot(x - (-34), z - (-128));

    let flat = 1.0;
    if (dOutpost < 22) flat = Math.min(flat, Math.max(0, (dOutpost - 14) / 8));
    if (dBridge < 20) flat = Math.min(flat, Math.max(0, (dBridge - 12) / 8));
    if (dSpawn < 14) flat = Math.min(flat, Math.max(0, (dSpawn - 8) / 6));
    if (dExtract < 16) flat = Math.min(flat, Math.max(0, (dExtract - 9) / 7));

    const h =
      Math.sin(x * 0.035) * Math.cos(z * 0.032) * 3.4 +
      Math.sin(x * 0.08 + z * 0.05) * 1.1;
    return h * flat;
  }

  function build(scene) {
    const tex = createTextures();
    const colliders = [];
    const barrels = [];
    const dynamicProps = { radarDish: null, tank: null, bridgeC4Mesh: null, radarC4Mesh: null, smokeParticles: null };

    // 1. Golden-Hour Desert Sky & Lighting
    scene.background = new THREE.Color(0xd89f66);
    scene.fog = new THREE.FogExp2(0xcfa06e, 0.0082);

    const hemi = new THREE.HemisphereLight(0xffe1b5, 0x6b4f32, 0.78);
    scene.add(hemi);

    const sun = new THREE.DirectionalLight(0xffd7a1, 1.85);
    sun.position.set(70, 95, 55);
    sun.castShadow = true;
    sun.shadow.mapSize.width = 2048;
    sun.shadow.mapSize.height = 2048;
    sun.shadow.camera.near = 10;
    sun.shadow.camera.far = 320;
    const d = 140;
    sun.shadow.camera.left = -d;
    sun.shadow.camera.right = d;
    sun.shadow.camera.top = d;
    sun.shadow.camera.bottom = -d;
    sun.shadow.bias = -0.0005;
    scene.add(sun);

    // Sun visual disc in sky
    const sunDisc = new THREE.Mesh(
      new THREE.SphereGeometry(9, 16, 16),
      new THREE.MeshBasicMaterial({ color: 0xfff0c4, fog: false })
    );
    sunDisc.position.set(140, 110, -180);
    scene.add(sunDisc);

    // 2. Undulating Desert Terrain
    const geo = new THREE.PlaneGeometry(360, 360, 110, 110);
    geo.rotateX(-Math.PI / 2);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const vx = pos.getX(i);
      const vz = pos.getZ(i);
      pos.setY(i, getTerrainHeight(vx, vz));
    }
    geo.computeVertexNormals();
    const terrain = new THREE.Mesh(
      geo,
      new THREE.MeshStandardMaterial({ map: tex.sand, roughness: 0.94, metalness: 0.02 })
    );
    terrain.receiveShadow = true;
    scene.add(terrain);

    // Helpers
    const matConcrete = new THREE.MeshStandardMaterial({ map: tex.concrete, roughness: 0.88 });
    const matDarkMetal = new THREE.MeshStandardMaterial({ color: 0x3b3f45, roughness: 0.55, metalness: 0.65 });
    const matOlive = new THREE.MeshStandardMaterial({ color: 0x4f5638, roughness: 0.72, metalness: 0.25 });
    const matCrate = new THREE.MeshStandardMaterial({ map: tex.crate, roughness: 0.85 });
    const matSandbag = new THREE.MeshStandardMaterial({ map: tex.sandbag, roughness: 0.95 });
    const matRedBarrel = new THREE.MeshStandardMaterial({ color: 0xb92b27, roughness: 0.45, metalness: 0.4 });

    function addBox(x, z, w, h, l, mat, yOffset = 0, solid = true) {
      const ty = getTerrainHeight(x, z);
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, l), mat);
      m.position.set(x, ty + h / 2 + yOffset, z);
      m.castShadow = true;
      m.receiveShadow = true;
      scene.add(m);
      if (solid) {
        colliders.push({
          minX: x - w / 2, maxX: x + w / 2,
          minZ: z - l / 2, maxZ: z + l / 2,
          topY: ty + h + yOffset,
        });
      }
      return m;
    }

    function addBarrel(x, z) {
      const ty = getTerrainHeight(x, z);
      const m = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, 1.35, 12), matRedBarrel.clone());
      m.position.set(x, ty + 0.68, z);
      m.castShadow = true;
      m.receiveShadow = true;
      scene.add(m);
      const b = { mesh: m, pos: m.position.clone(), hp: 35, exploded: false };
      barrels.push(b);
      return b;
    }

    // 3. Spawn Ridge Cover (Insertion Point)
    addBox(-5, 22, 4.5, 1.1, 1.1, matSandbag);
    addBox(5, 22, 4.5, 1.1, 1.1, matSandbag);
    addBox(-9, 25, 2.2, 1.6, 2.2, matCrate);

    // 4. OUTPOST ALPHA (Objective 1: Radar Dish at 0, -42)
    // Concrete Bunker
    addBox(-11, -40, 8, 4.2, 10, matConcrete);
    addBox(12, -44, 7, 3.8, 8, matConcrete);
    // Sandbag perimeter walls
    addBox(-5, -28, 7, 1.2, 1.2, matSandbag);
    addBox(6, -28, 7, 1.2, 1.2, matSandbag);
    addBox(-16, -34, 1.2, 1.2, 8, matSandbag);
    addBox(16, -35, 1.2, 1.2, 8, matSandbag);
    // Watchtower
    addBox(14, -30, 3.6, 7.5, 3.6, matConcrete);
    // Crates & Explosive Barrels
    addBox(-4, -38, 2.2, 1.8, 2.2, matCrate);
    addBox(5, -40, 2.0, 1.6, 2.0, matCrate);
    addBarrel(-2, -33);
    addBarrel(8, -36);
    addBarrel(-8, -46);

    // Radar Tower + Rotating Parabolic Dish (Objective 1)
    const radarGroup = new THREE.Group();
    const ry = getTerrainHeight(0, -45);
    radarGroup.position.set(0, ry, -45);
    const towerBase = new THREE.Mesh(new THREE.BoxGeometry(3.4, 5.2, 3.4), matDarkMetal);
    towerBase.position.y = 2.6;
    towerBase.castShadow = true;
    radarGroup.add(towerBase);

    const dishPivot = new THREE.Group();
    dishPivot.position.y = 6.2;
    const dish = new THREE.Mesh(
      new THREE.CylinderGeometry(3.2, 0.7, 1.3, 18, 1, true),
      new THREE.MeshStandardMaterial({ color: 0xd9dde2, roughness: 0.4, metalness: 0.7, side: THREE.DoubleSide })
    );
    dish.rotation.x = Math.PI / 2.6;
    dish.castShadow = true;
    dishPivot.add(dish);
    const needle = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 2.2, 8), matDarkMetal);
    needle.rotation.x = Math.PI / 2.6;
    needle.position.z = 1.2;
    dishPivot.add(needle);
    radarGroup.add(dishPivot);
    scene.add(radarGroup);
    dynamicProps.radarDish = dishPivot;
    dynamicProps.radarGroup = radarGroup;
    colliders.push({ minX: -2, maxX: 2, minZ: -47, maxZ: -43, topY: ry + 6 });

    // 5. DESERT BRIDGE & T-72 TANK (Objective 2 at 32, -105)
    const by = getTerrainHeight(32, -105);
    // Bridge deck & side walls
    addBox(32, -105, 11, 1.2, 24, matConcrete, 0, false);
    addBox(26.5, -105, 1.1, 2.2, 24, matConcrete);
    addBox(37.5, -105, 1.1, 2.2, 24, matConcrete);
    // Checkpoint guardhouse & cover
    addBox(20, -92, 5.5, 3.6, 5.5, matConcrete);
    addBox(29, -89, 5, 1.2, 1.2, matSandbag);
    addBarrel(25, -96);
    addBarrel(36, -98);

    // T-72 Enemy Tank on the Bridge
    const tank = new THREE.Group();
    tank.position.set(32, by + 1.2, -105);
    const hull = new THREE.Mesh(new THREE.BoxGeometry(4.2, 1.6, 7.6), matOlive);
    hull.position.y = 0.9;
    hull.castShadow = true;
    tank.add(hull);
    const turret = new THREE.Mesh(new THREE.CylinderGeometry(1.55, 1.85, 1.1, 12), matOlive);
    turret.position.y = 2.15;
    turret.castShadow = true;
    tank.add(turret);
    const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.2, 5.4, 10), matDarkMetal);
    barrel.rotation.x = Math.PI / 2;
    barrel.position.set(0, 2.2, 3.4);
    barrel.castShadow = true;
    tank.add(barrel);
    scene.add(tank);
    dynamicProps.tank = tank;
    colliders.push({ minX: 29.5, maxX: 34.5, minZ: -109, maxZ: -101, topY: by + 4 });

    // 6. EXTRACTION ZONE LZ BRAVO (Objective 3 at -34, -128)
    const ey = getTerrainHeight(-34, -128);
    const lzRing = new THREE.Mesh(
      new THREE.RingGeometry(5.5, 6.4, 32),
      new THREE.MeshBasicMaterial({ color: 0x34d399, side: THREE.DoubleSide, transparent: true, opacity: 0.75 })
    );
    lzRing.rotation.x = -Math.PI / 2;
    lzRing.position.set(-34, ey + 0.15, -128);
    scene.add(lzRing);

    // Green flare beacon light
    const flareLight = new THREE.PointLight(0x34d399, 2.5, 22);
    flareLight.position.set(-34, ey + 1.2, -128);
    scene.add(flareLight);

    // 7. Scattered Desert Rocks & Boulders for natural cover
    const rockMat = new THREE.MeshStandardMaterial({ color: 0x9b7e57, roughness: 0.96 });
    const rockCoords = [
      [-22, 8, 2.8], [19, 4, 3.2], [-18, -14, 2.4], [22, -20, 3.0],
      [-28, -58, 3.6], [10, -72, 2.8], [-12, -84, 3.4], [-22, -108, 3.2],
      [48, -76, 4.0], [-42, -92, 3.8], [6, -120, 3.0],
    ];
    rockCoords.forEach(([rx, rz, rs]) => {
      const rMesh = new THREE.Mesh(new THREE.DodecahedronGeometry(rs, 0), rockMat);
      const ry2 = getTerrainHeight(rx, rz);
      rMesh.position.set(rx, ry2 + rs * 0.45, rz);
      rMesh.scale.set(1.2, 0.75, 1.1);
      rMesh.castShadow = true;
      rMesh.receiveShadow = true;
      scene.add(rMesh);
      colliders.push({ minX: rx - rs, maxX: rx + rs, minZ: rz - rs, maxZ: rz + rs, topY: ry2 + rs });
    });

    // 8. Atmospheric Floating Sandstorm Dust Particles
    const pCount = 700;
    const pGeo = new THREE.BufferGeometry();
    const pPos = new Float32Array(pCount * 3);
    for (let i = 0; i < pCount; i++) {
      pPos[i * 3] = (Math.random() - 0.5) * 240;
      pPos[i * 3 + 1] = Math.random() * 24 + 1;
      pPos[i * 3 + 2] = (Math.random() - 0.5) * 260 - 40;
    }
    pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
    const dustPoints = new THREE.Points(
      pGeo,
      new THREE.PointsMaterial({ color: 0xf4cfa0, size: 0.45, transparent: true, opacity: 0.48 })
    );
    scene.add(dustPoints);
    dynamicProps.dustPoints = dustPoints;

    return {
      colliders,
      barrels,
      dynamicProps,
      getTerrainHeight,
      objectives: {
        radar: { pos: new THREE.Vector3(0, ry + 1, -45), done: false, planted: false, timer: 0 },
        bridge: { pos: new THREE.Vector3(32, by + 1.5, -105), done: false, planted: false, timer: 0 },
        extract: { pos: new THREE.Vector3(-34, ey + 1, -128), done: false },
      },
    };
  }

  return { build, getTerrainHeight };
})();
