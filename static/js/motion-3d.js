/* Local, decorative Three.js scenes. No data requests, controls, or paid APIs. */
import * as THREE from '../vendor/three.module.min.js';

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
const frameInterval = 1000 / 30;
const violet = new THREE.Color('#8654f5');
const paleViolet = new THREE.Color('#b59bff');
const controllers = [];
const clamp = (value, low, high) => Math.max(low, Math.min(high, value));

function studioEnvironment(renderer) {
  const source = document.createElement('canvas');
  source.width = 1024;
  source.height = 512;
  const ctx = source.getContext('2d');
  ctx.fillStyle = '#181526';
  ctx.fillRect(0, 0, 1024, 512);
  const strips = [
    [90, 35, 110, 420, '#f5eeff'],
    [710, 45, 72, 360, '#a47aff'],
    [380, 0, 210, 55, '#d9cdff'],
    [840, 310, 150, 130, '#6339c8'],
  ];
  strips.forEach(([x, y, width, height, color]) => {
    ctx.shadowColor = color;
    ctx.shadowBlur = 30;
    ctx.fillStyle = color;
    ctx.fillRect(x, y, width, height);
  });
  ctx.shadowBlur = 0;
  const map = new THREE.CanvasTexture(source);
  map.colorSpace = THREE.SRGBColorSpace;
  map.mapping = THREE.EquirectangularReflectionMapping;
  const generator = new THREE.PMREMGenerator(renderer);
  const environment = generator.fromEquirectangular(map);
  map.dispose();
  generator.dispose();
  return environment;
}

function glowTexture() {
  const source = document.createElement('canvas');
  source.width = source.height = 128;
  const ctx = source.getContext('2d');
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  gradient.addColorStop(0, 'rgba(156,98,255,.55)');
  gradient.addColorStop(0.3, 'rgba(126,65,244,.18)');
  gradient.addColorStop(1, 'rgba(89,35,191,0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);
  const texture = new THREE.CanvasTexture(source);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function addLighting(scene) {
  scene.add(new THREE.HemisphereLight('#c7b7ff', '#161021', 2.3));
  const key = new THREE.DirectionalLight('#f8f3ff', 3.2);
  key.position.set(4, 5, 6);
  scene.add(key);
  const rim = new THREE.DirectionalLight('#9965ff', 4);
  rim.position.set(-4, 1, 2);
  scene.add(rim);
  const blue = new THREE.PointLight('#687cff', 7, 12, 2);
  blue.position.set(1.5, -0.6, 3);
  scene.add(blue);
}

function stepTexture(step) {
  const source = document.createElement('canvas');
  source.width = 256;
  source.height = 300;
  const ctx = source.getContext('2d');
  ctx.strokeStyle = 'rgba(186,156,255,.72)';
  ctx.lineWidth = 3;
  ctx.strokeRect(12, 12, 232, 276);
  ctx.fillStyle = '#c3aaff';
  ctx.textAlign = 'center';
  ctx.font = '76px Arial';
  ctx.fillText(`0${step}`, 128, 169);
  ctx.fillStyle = '#9472ce';
  ctx.font = '14px Arial';
  ctx.fillText(['REPORT', 'REVIEW', 'CONFIRM'][step - 1], 128, 222);
  const texture = new THREE.CanvasTexture(source);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function particleField() {
  const count = 54;
  const positions = new Float32Array(count * 3);
  const sizes = new Float32Array(count);
  const seeds = new Float32Array(count);
  for (let i = 0; i < count; i++) {
    const side = i % 2 ? 1 : -1;
    positions[i * 3] = side * (0.58 + ((i * 0.618) % 1) * 0.38);
    positions[i * 3 + 1] = (((i * 0.382) % 1) - 0.5) * 1.85;
    positions[i * 3 + 2] = ((i * 0.173) % 1) * 2 - 1;
    sizes[i] = 0.11 + (i % 4) * 0.04;
    seeds[i] = i * 1.13;
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('aSize', new THREE.BufferAttribute(sizes, 1));
  geometry.setAttribute('aSeed', new THREE.BufferAttribute(seeds, 1));
  const material = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 }, uExtent: { value: new THREE.Vector2(4, 2.3) } },
    vertexShader: `attribute float aSize; attribute float aSeed;
      uniform float uTime; uniform vec2 uExtent;
      void main(){vec3 p=position;p.xy*=uExtent;p.y+=sin(uTime*.22+aSeed)*.09;
        vec4 mv=modelViewMatrix*vec4(p,1.);gl_Position=projectionMatrix*mv;
        gl_PointSize=clamp(aSize*210./max(1.,-mv.z),1.,14.);}`,
    fragmentShader: `void main(){float r=length(gl_PointCoord-.5);float g=exp(-r*r*28.);
      vec3 c=mix(vec3(.53,.31,1.),vec3(.9,.86,1.),pow(g,3.)*.7);
      gl_FragColor=vec4(c,g*.72);}`,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  return new THREE.Points(geometry, material);
}

function buildHero(scene, camera) {
  const objects = [];
  const anchors = [[-0.81, 0.46], [0.78, -0.4], [-0.64, -0.69], [0.77, 0.58], [-0.93, -0.29]];
  for (let step = 1; step <= 3; step++) {
    const group = new THREE.Group();
    const backing = new THREE.Mesh(new THREE.BoxGeometry(0.88, 1.05, 0.045), new THREE.MeshPhysicalMaterial({ color: '#292039', metalness: 0.4, roughness: 0.29, transparent: true, opacity: 0.38, clearcoat: 1 }));
    group.add(backing);
    const panel = new THREE.Mesh(new THREE.PlaneGeometry(0.88, 1.05), new THREE.MeshBasicMaterial({ map: stepTexture(step), transparent: true, opacity: 0.62, depthWrite: false, side: THREE.DoubleSide }));
    panel.position.z = 0.026;
    group.add(panel);
    group.rotation.set(0.18 - step * 0.08, step % 2 ? 0.28 : -0.27, step % 2 ? -0.18 : 0.18);
    scene.add(group);
    objects.push({ group, anchor: anchors[step - 1], index: step, kind: 'panel' });
  }
  for (let i = 0; i < 2; i++) {
    const group = new THREE.Group();
    const geometry = new THREE.BoxGeometry(0.72, 0.72, 0.72);
    const shell = new THREE.Mesh(geometry, new THREE.MeshPhysicalMaterial({ color: '#7550ba', roughness: 0.18, metalness: 0.2, transmission: 0.35, thickness: 0.14, transparent: true, opacity: 0.12, clearcoat: 1 }));
    group.add(shell);
    group.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry), new THREE.LineBasicMaterial({ color: paleViolet, transparent: true, opacity: 0.48 })));
    group.rotation.set(0.4, 0.58, 0.16);
    scene.add(group);
    objects.push({ group, anchor: anchors[i + 3], index: i + 4, kind: 'cube' });
  }
  const particles = particleField();
  scene.add(particles);
  let extent = new THREE.Vector2(4, 2.3);
  return {
    resize(aspect) {
      camera.position.set(0, 0, 7.2);
      camera.lookAt(0, 0, 0);
      const halfHeight = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.position.z;
      extent.set(halfHeight * aspect, halfHeight);
      particles.material.uniforms.uExtent.value.copy(extent);
    },
    update(time) {
      objects.forEach(({ group, anchor, index, kind }) => {
        group.position.set(anchor[0] * extent.x, anchor[1] * extent.y + Math.sin(time * 0.35 + index) * 0.08, -0.35);
        group.scale.setScalar(Math.min(1, extent.x / 2.4));
        if (kind === 'cube') group.rotation.set(0.36 + time * 0.055, 0.5 + time * 0.12, Math.sin(time * 0.2 + index) * 0.15);
        else group.rotation.y = Math.sin(time * 0.23 + index) * 0.22;
      });
      particles.material.uniforms.uTime.value = time;
    },
  };
}

function buildRibbon(scene, camera) {
  const geometry = new THREE.PlaneGeometry(10.8, 3.7, 64, 22);
  const original = geometry.attributes.position.array.slice();
  const colors = new Float32Array(geometry.attributes.position.count * 3);
  const color = new THREE.Color();
  for (let i = 0; i < geometry.attributes.position.count; i++) {
    const u = geometry.attributes.uv.getX(i);
    color.lerpColors(new THREE.Color('#402385'), new THREE.Color('#ae86ff'), Math.sin(u * Math.PI) * 0.75 + 0.15);
    colors.set([color.r, color.g, color.b], i * 3);
  }
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  const material = new THREE.MeshPhysicalMaterial({ color: '#d3baff', vertexColors: true, metalness: 0.22, roughness: 0.23, transmission: 0.22, thickness: 0.16, ior: 1.35, clearcoat: 1, clearcoatRoughness: 0.16, side: THREE.DoubleSide, transparent: true, opacity: 0.85, emissive: violet, emissiveIntensity: 0.1 });
  const cloth = new THREE.Mesh(geometry, material);
  cloth.rotation.set(-0.47, 0.08, -0.12);
  scene.add(cloth);
  const glint = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ color: '#ccb9ff', wireframe: true, transparent: true, opacity: 0.006, depthWrite: false, side: THREE.DoubleSide }));
  glint.rotation.copy(cloth.rotation);
  glint.position.z = 0.003;
  scene.add(glint);
  return {
    resize() {
      camera.position.set(0, 0.6, 8.8);
      camera.lookAt(0, 0, 0);
    },
    update(time) {
      const positions = geometry.attributes.position.array;
      for (let i = 0; i < positions.length; i += 3) {
        const x = original[i];
        const y = original[i + 1];
        const along = x / 5.4;
        positions[i + 1] = y + Math.sin(along * 3.4 + time * 0.35) * 0.54;
        positions[i + 2] = Math.sin(along * 4.7 + y * 0.65 + time * 0.42) * 0.45 + Math.cos(along * 2.4 - time * 0.27) * y * 0.22;
      }
      geometry.attributes.position.needsUpdate = true;
      geometry.computeVertexNormals();
    },
  };
}

function buildHourglass(scene, camera) {
  const group = new THREE.Group();
  scene.add(group);
  const profile = [];
  for (let i = 0; i <= 64; i++) {
    const y = -1.65 + i / 64 * 3.3;
    const radius = 0.11 + 1.01 * Math.pow(Math.sin(Math.abs(y) / 1.65 * Math.PI / 2), 1.45);
    profile.push(new THREE.Vector2(radius, y));
  }
  const glass = new THREE.Mesh(new THREE.LatheGeometry(profile, 72), new THREE.MeshPhysicalMaterial({ color: '#e3d9ff', roughness: 0.055, metalness: 0, transmission: 0.96, thickness: 0.16, ior: 1.46, clearcoat: 1, clearcoatRoughness: 0.03, transparent: true, opacity: 0.68, side: THREE.DoubleSide, envMapIntensity: 1.1 }));
  group.add(glass);
  const rimMaterial = new THREE.MeshPhysicalMaterial({ color: '#bda2ff', metalness: 0.9, roughness: 0.16, clearcoat: 1, envMapIntensity: 1.5 });
  for (const y of [-1.65, 1.65]) {
    const rim = new THREE.Mesh(new THREE.TorusGeometry(1.12, 0.032, 12, 72), rimMaterial);
    rim.rotation.x = Math.PI / 2;
    rim.position.y = y;
    group.add(rim);
    const innerRim = new THREE.Mesh(new THREE.TorusGeometry(1.06, 0.012, 8, 64), new THREE.MeshBasicMaterial({ color: '#d5c2ff', transparent: true, opacity: 0.42 }));
    innerRim.rotation.x = Math.PI / 2;
    innerRim.position.y = y;
    group.add(innerRim);
  }
  const sandMaterial = new THREE.MeshStandardMaterial({ color: '#8d58f5', roughness: 0.56, metalness: 0.06, emissive: '#7540d2', emissiveIntensity: 0.58 });
  const bottomSand = new THREE.Mesh(new THREE.ConeGeometry(0.85, 0.76, 56), sandMaterial);
  bottomSand.position.y = -1.27;
  group.add(bottomSand);
  const upperSand = new THREE.Mesh(new THREE.ConeGeometry(0.65, 0.68, 48), sandMaterial);
  upperSand.rotation.z = Math.PI;
  upperSand.position.y = 1.03;
  group.add(upperSand);

  const grainCount = 170;
  const grains = new THREE.InstancedMesh(new THREE.SphereGeometry(0.021, 6, 4), new THREE.MeshStandardMaterial({ color: '#a675ff', roughness: 0.45, emissive: '#8c54f5', emissiveIntensity: 1.1 }), grainCount);
  const dummy = new THREE.Object3D();
  group.add(grains);
  const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.65 }));
  halo.position.set(0, -0.8, -0.45);
  halo.scale.set(3.2, 3.2, 1);
  scene.add(halo);
  return {
    resize(aspect) {
      camera.position.set(0, 0.25, Math.max(6.6, 4.5 / aspect));
      camera.lookAt(0, 0, 0);
    },
    update(time) {
      group.rotation.set(Math.sin(time * 0.16) * 0.045, time * 0.16 + 0.3, -0.12 + Math.sin(time * 0.12) * 0.035);
      for (let i = 0; i < grainCount; i++) {
        if (i < 45) {
          const progress = (time * 0.28 + i / 45) % 1;
          dummy.position.set(Math.sin(i * 2.4) * 0.038, 0.92 - progress * 2.1, Math.cos(i * 1.7) * 0.038);
          dummy.scale.setScalar(0.6 + i % 3 * 0.2);
        } else {
          const radius = Math.sqrt(((i * 0.618) % 1)) * 0.8;
          const angle = i * 2.399963;
          dummy.position.set(Math.cos(angle) * radius, -1.63 + 0.73 * (1 - radius / 0.85) + Math.sin(i) * 0.013, Math.sin(angle) * radius);
          dummy.scale.setScalar(0.72 + i % 4 * 0.13);
        }
        dummy.updateMatrix();
        grains.setMatrixAt(i, dummy.matrix);
      }
      grains.instanceMatrix.needsUpdate = true;
    },
  };
}

/* A static-compatible Canvas2D fallback keeps unsupported browsers usable. */
function paintFallback(ctx, width, height, kind, time) {
  ctx.clearRect(0, 0, width, height);
  const glow = ctx.createRadialGradient(width * 0.52, height * 0.58, 0, width * 0.52, height * 0.58, Math.max(width, height) * 0.5);
  glow.addColorStop(0, 'rgba(134,84,245,.11)');
  glow.addColorStop(1, 'rgba(134,84,245,0)');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, width, height);
  if (kind === 'ribbon') {
    for (let layer = 0; layer < 6; layer++) {
      const gradient = ctx.createLinearGradient(0, 0, width, height);
      gradient.addColorStop(0, 'rgba(91,49,179,0)');
      gradient.addColorStop(0.5, `rgba(158,107,255,${0.13 - layer * 0.014})`);
      gradient.addColorStop(1, 'rgba(104,53,222,0)');
      ctx.fillStyle = gradient;
      ctx.beginPath();
      for (let x = 0; x <= width; x += 8) {
        const y = height * 0.52 + Math.sin(x / width * 5 + time * 0.35) * height * 0.16 + layer * 6;
        x ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
      }
      for (let x = width; x >= 0; x -= 8) ctx.lineTo(x, height * 0.66 + Math.sin(x / width * 5 + time * 0.35 + 0.6) * height * 0.1 + layer * 6);
      ctx.closePath();
      ctx.fill();
    }
  } else if (kind === 'hourglass') {
    const cx = width / 2;
    const cy = height / 2;
    const h = Math.min(height * 0.38, width * 0.52);
    const r = h * 0.6;
    ctx.strokeStyle = '#b69bff';
    ctx.lineWidth = 1.7;
    ctx.beginPath();
    ctx.moveTo(cx - r, cy - h);
    ctx.bezierCurveTo(cx - r, cy - h * 0.3, cx - 7, cy - 14, cx - 6, cy);
    ctx.bezierCurveTo(cx - 7, cy + 14, cx - r, cy + h * 0.3, cx - r, cy + h);
    ctx.lineTo(cx + r, cy + h);
    ctx.bezierCurveTo(cx + r, cy + h * 0.3, cx + 7, cy + 14, cx + 6, cy);
    ctx.bezierCurveTo(cx + 7, cy - 14, cx + r, cy - h * 0.3, cx + r, cy - h);
    ctx.closePath();
    ctx.fillStyle = 'rgba(171,133,255,.045)';
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = 'rgba(145,91,247,.58)';
    ctx.beginPath();
    ctx.moveTo(cx - r * 0.82, cy + h * 0.94);
    ctx.lineTo(cx, cy + h * 0.48);
    ctx.lineTo(cx + r * 0.82, cy + h * 0.94);
    ctx.fill();
    for (let i = 0; i < 14; i++) {
      const y = cy - h * 0.5 + ((time * 0.2 + i / 14) % 1) * h * 1.2;
      ctx.beginPath(); ctx.arc(cx + Math.sin(i * 2.3) * 2, y, 1.2, 0, Math.PI * 2); ctx.fill();
    }
  } else {
    const size = Math.min(width * 0.13, 70);
    [[0.12, 0.26], [0.83, 0.6], [0.18, 0.77]].forEach(([x, y], index) => {
      ctx.save();
      ctx.translate(width * x, height * y + Math.sin(time * 0.3 + index) * 4);
      ctx.rotate(index % 2 ? 0.16 : -0.14);
      ctx.strokeStyle = 'rgba(181,155,255,.44)';
      ctx.lineWidth = 1;
      ctx.strokeRect(-size / 2, -size * 0.6, size, size * 1.2);
      ctx.font = `${size * 0.42}px Arial`; ctx.textAlign = 'center'; ctx.fillStyle = '#9a78df'; ctx.fillText(`0${index + 1}`, 0, size * 0.12);
      ctx.restore();
    });
  }
}

function initialiseHost(host) {
  if (host.dataset.threeInitialized) return;
  host.dataset.threeInitialized = 'true';
  const kind = host.dataset['3d'];
  const stage = host.closest('[data-journey-stage]');
  let canvas = document.createElement('canvas');
  canvas.className = 'motion-3d-canvas';
  canvas.setAttribute('aria-hidden', 'true');
  Object.assign(canvas.style, { position: 'absolute', inset: '0', width: '100%', height: '100%', pointerEvents: 'none' });
  host.append(canvas);
  let renderer;
  let scene;
  let camera;
  let environment;
  let artwork;
  let fallback;
  let width = 1;
  let height = 1;
  let ratio = 1;
  let visible = false;
  let frame = 0;
  let lastPaint = 0;
  let elapsed = 0;

  function useFallback() {
    if (fallback) return;
    renderer?.dispose();
    environment?.dispose();
    canvas.remove();
    canvas = document.createElement('canvas');
    canvas.className = 'motion-3d-canvas';
    canvas.setAttribute('aria-hidden', 'true');
    Object.assign(canvas.style, { position: 'absolute', inset: '0', width: '100%', height: '100%', pointerEvents: 'none' });
    host.append(canvas);
    fallback = canvas.getContext('2d');
    renderer = null;
    host.dataset['3dRenderer'] = 'canvas2d';
    host.dataset.renderer = 'canvas2d';
    host.dataset['3dState'] = 'fallback';
  }

  try {
    const context = canvas.getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'low-power' });
    if (!context) throw new Error('WebGL2 is unavailable.');
    renderer = new THREE.WebGLRenderer({ canvas, context, alpha: true, antialias: true, powerPreference: 'low-power' });
    renderer.setClearColor('#080810', 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.13;
    renderer.debug.onShaderError = () => { throw new Error('WebGL shader compilation is unavailable.'); };
    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(35, 1, 0.1, 60);
    environment = studioEnvironment(renderer);
    scene.environment = environment.texture;
    addLighting(scene);
    artwork = kind === 'ribbon' ? buildRibbon(scene, camera) : kind === 'hourglass' ? buildHourglass(scene, camera) : buildHero(scene, camera);
    host.dataset['3dRenderer'] = 'webgl';
    host.dataset.renderer = 'webgl';
    canvas.addEventListener('webglcontextlost', event => { event.preventDefault(); useFallback(); resize(); sync(); });
  } catch {
    useFallback();
  }

  function paint() {
    if (width < 2 || height < 2) return;
    if (renderer) {
      try {
        artwork.update(elapsed);
        renderer.render(scene, camera);
      } catch {
        useFallback();
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
      }
    }
    if (fallback) {
      fallback.setTransform(ratio, 0, 0, ratio, 0, 0);
      paintFallback(fallback, width, height, kind, elapsed);
    }
    if (stage && !reducedMotion.matches && !document.documentElement.classList.contains('motion-off')) stage.dataset.activeStep = String(Math.floor(elapsed / 4) % 3 + 1);
  }

  function stop(state, reason) {
    cancelAnimationFrame(frame);
    frame = 0;
    lastPaint = 0;
    host.dataset['3dState'] = state;
    host.dataset['3dReason'] = reason;
  }

  function tick(now) {
    if (reducedMotion.matches || document.hidden || !visible || document.documentElement.classList.contains('motion-off') || !host.isConnected) { sync(); return; }
    if (!lastPaint || now - lastPaint >= frameInterval) {
      if (lastPaint) elapsed += Math.min(0.1, (now - lastPaint) / 1000);
      paint();
      lastPaint = now;
    }
    frame = requestAnimationFrame(tick);
  }

  function sync() {
    if (reducedMotion.matches) {
      stop('static', 'reduced-motion');
      paint();
    } else if (document.documentElement.classList.contains('motion-off')) {
      stop('paused', 'user-preference');
      paint();
    } else if (document.hidden || !visible || width < 2 || height < 2) {
      stop('paused', document.hidden ? 'hidden-tab' : 'offscreen');
    } else if (!frame) {
      host.dataset['3dState'] = renderer ? 'running' : 'fallback';
      host.dataset['3dReason'] = renderer ? '' : 'webgl-unavailable';
      lastPaint = 0;
      frame = requestAnimationFrame(tick);
    }
  }

  function resize() {
    const bounds = host.getBoundingClientRect();
    width = Math.max(1, Math.round(bounds.width));
    height = Math.max(1, Math.round(bounds.height));
    ratio = Math.min(window.devicePixelRatio || 1, 1.5);
    if (renderer) {
      renderer.setPixelRatio(ratio);
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
      artwork.resize(camera.aspect);
    } else {
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
    }
    paint();
    sync();
  }

  if ('IntersectionObserver' in window) new IntersectionObserver(entries => { visible = entries.some(entry => entry.isIntersecting); sync(); }, { threshold: 0 }).observe(host);
  else visible = true;
  if ('ResizeObserver' in window) new ResizeObserver(resize).observe(host);
  else window.addEventListener('resize', resize, { passive: true });
  resize();
  controllers.push({ sync, resize, stop: () => stop('paused', 'page-hidden') });
}

function initialise() {
  document.querySelectorAll('[data-3d]').forEach(initialiseHost);
  new MutationObserver(() => controllers.forEach(controller => controller.sync())).observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
  reducedMotion.addEventListener('change', () => controllers.forEach(controller => controller.sync()));
  document.addEventListener('visibilitychange', () => controllers.forEach(controller => controller.sync()));
  window.addEventListener('pagehide', () => controllers.forEach(controller => controller.stop()));
  window.addEventListener('pageshow', () => controllers.forEach(controller => { controller.resize(); controller.sync(); }));
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialise, { once: true });
else initialise();
