"use strict";

// Una mano con volumen a partir de los 21 puntos. No hay ningún modelo 3D descargado: hay un
// esqueleto con proporciones de mano de verdad y carne alrededor, y la tarjeta gráfica calcula para
// cada píxel dónde toca la superficie y cómo le da la luz (raymarching).
//
// Los puntos de la cámara tiemblan y se equivocan en la profundidad. Si la mano se dibujara
// directamente sobre ellos saldría deformada, así que de ellos solo se sacan los ángulos.

// Medidas en «palmas» (de la muñeca al nudillo del corazón, unos 9,5 cm). Ejes de la palma:
// x hacia el meñique, y hacia los dedos, z hacia donde mira la palma.
const NUDILLO = [[-0.265, 0.955, 0.0], [-0.01, 1.0, -0.03], [0.215, 0.935, -0.015], [0.4, 0.82, 0.03]];
const FALANGES = [[0.455, 0.27, 0.2], [0.5, 0.31, 0.215], [0.465, 0.295, 0.21], [0.365, 0.215, 0.185]];
const GROSOR = [[0.1, 0.092, 0.08, 0.066], [0.102, 0.094, 0.082, 0.068], [0.098, 0.088, 0.077, 0.064], [0.088, 0.076, 0.067, 0.056]];
const PULGAR = { base: [-0.2, 0.2, 0.09], huesos: [0.47, 0.335, 0.24], grosor: [0.13, 0.107, 0.1, 0.076] };
const ALMOHADILLAS = 3;
const HUESOS = ALMOHADILLAS + 15; // y tres por dedo
const PLACAS = 4; // palma (dos mitades), piel del pulgar y antebrazo

const VERTICES = `#version 300 es
in vec2 v;
void main() { gl_Position = vec4(v, 0., 1.); }`;

const PIXELES = `#version 300 es
precision highp float;
uniform vec4 A[${HUESOS}], B[${HUESOS}]; // extremos de cada hueso y su grosor
uniform vec4 C[${HUESOS}];               // hacia dónde tiene la yema, y cuánto abulta
uniform vec4 Q[${PLACAS * 4}];           // esquinas de cada placa y su grosor
uniform vec4 E[5];                       // esfera que encierra cada dedo
uniform vec3 una[5];                     // hacia dónde mira la uña de cada dedo
uniform vec3 arriba, lado, dentro, muneca; // ejes de la palma: dedos, meñique y hacia la palma
uniform vec2 tam;
uniform float alto;
out vec4 salida;

float hueso(vec3 q, int i) {
  vec3 pa = q - A[i].xyz, ba = B[i].xyz - A[i].xyz;
  float h = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.);
  vec3 fuera = pa - ba * h;
  float d = length(fuera);
  // La carne está en el lado de la yema; por el dorso casi se toca el hueso
  float yema = dot(fuera, C[i].xyz) / max(d, 1e-4);
  return d - mix(A[i].w, B[i].w, h) - C[i].w * 4. * h * (1. - h) * yema;
}
float cuadrado(vec3 v) { return dot(v, v); }
float placa(vec3 q, int i) { // distancia a un cuadrilátero con grosor
  vec3 a = Q[i].xyz, b = Q[i + 1].xyz, c = Q[i + 2].xyz, d = Q[i + 3].xyz;
  vec3 ba = b - a, pa = q - a, cb = c - b, pb = q - b, dc = d - c, pc = q - c, ad = a - d, pd = q - d;
  vec3 n = cross(ba, ad);
  bool dentroDe = sign(dot(cross(ba, n), pa)) + sign(dot(cross(cb, n), pb)) + sign(dot(cross(dc, n), pc)) + sign(dot(cross(ad, n), pd)) >= 3.;
  float l = dentroDe
    ? dot(n, pa) * dot(n, pa) / cuadrado(n)
    : min(min(cuadrado(ba * clamp(dot(ba, pa) / cuadrado(ba), 0., 1.) - pa), cuadrado(cb * clamp(dot(cb, pb) / cuadrado(cb), 0., 1.) - pb)),
          min(cuadrado(dc * clamp(dot(dc, pc) / cuadrado(dc), 0., 1.) - pc), cuadrado(ad * clamp(dot(ad, pd) / cuadrado(ad), 0., 1.) - pd)));
  return sqrt(l) - Q[i].w;
}
float fundir(float a, float b, float k) {
  float h = max(k - abs(a - b), 0.) / k;
  return min(a, b) - h * h * k * .25;
}
float palma(vec3 q) {
  float d = min(placa(q, 0), placa(q, 4)); // las dos mitades están en el mismo plano
  d = fundir(d, placa(q, 12), .16);
  d = fundir(d, hueso(q, 0), .12);
  d = fundir(d, hueso(q, 1), .12);
  return fundir(d, hueso(q, 2), .08);
}
float mano(vec3 q) {
  float p = palma(q), piel = placa(q, 8), d = p;
  for (int f = 0; f < 5; f++) {
    if (length(q - E[f].xyz) - E[f].w > d) continue; // este dedo queda lejos: no hace falta medirlo
    int i = ${ALMOHADILLAS} + f * 3;
    // Solo la primera falange se funde con la palma: así un puño no se derrite
    float base = hueso(q, i);
    if (f == 0) base = fundir(base, piel, .10);
    base = fundir(p, base, f == 0 ? .13 : .085);
    d = min(d, fundir(base, fundir(hueso(q, i + 1), hueso(q, i + 2), .012), .014));
  }
  return d;
}
vec3 normalEn(vec3 q) {
  vec2 e = vec2(1, -1) * .004;
  return normalize(e.xyy * mano(q + e.xyy) + e.yyx * mano(q + e.yyx) + e.yxy * mano(q + e.yxy) + e.xxx * mano(q + e.xxx));
}
float sombra(vec3 q, vec3 luz) {
  float s = 1., t = .05;
  for (int i = 0; i < 14; i++) {
    float d = mano(q + luz * t);
    s = min(s, .5 + .5 * d / (.16 * t));
    if (s < 0. || t > 1.4) break;
    t += clamp(d, .035, .16);
  }
  s = max(s, 0.);
  return s * s * (3. - 2. * s);
}
float azar(vec3 p) {
  p = fract(p * vec3(.1031, .103, .0973));
  p += dot(p, p.yxz + 33.33);
  return fract((p.x + p.y) * p.z);
}
float ruido(vec3 p) {
  vec3 i = floor(p), f = fract(p);
  f = f * f * (3. - 2. * f);
  vec2 o = vec2(0, 1);
  return mix(
    mix(mix(azar(i), azar(i + o.yxx), f.x), mix(azar(i + o.xyx), azar(i + o.yyx), f.x), f.y),
    mix(mix(azar(i + o.xxy), azar(i + o.yxy), f.x), mix(azar(i + o.xyy), azar(i + o.yyy), f.x), f.y), f.z);
}
float raya(float d, float ancho) { return exp(-d * d / (ancho * ancho)); }

void main() {
  vec2 uv = (gl_FragCoord.xy * 2. - tam) / tam.y * alto;
  vec3 ojo = vec3(0, 0, 7), rayo = normalize(vec3(uv, 0) - ojo);
  float t = 5., d = 1., cerca = 1., tCerca = 5.;
  float pixel = 2. * alto / tam.y;
  for (int i = 0; i < 56; i++) {
    d = mano(ojo + rayo * t);
    if (d < cerca) { cerca = d; tCerca = t; }
    if (d < .0015 || t > 9.2) break;
    t += d * .92;
  }
  float cubre = d < .0015 ? 1. : 1. - smoothstep(0., pixel * 1.3, cerca); // borde sin dientes
  if (cubre <= 0.) discard;
  vec3 q = ojo + rayo * tCerca;
  // El antebrazo se desvanece, y nada se corta en seco al borde del lienzo
  vec2 orilla = 1. - smoothstep(.86, 1., abs(uv) / vec2(alto * tam.x / tam.y, alto));
  cubre *= smoothstep(-.40, -.08, dot(q - muneca, arriba)) * orilla.x * orilla.y;
  if (cubre < .004) discard;
  vec3 n = normalEn(q);

  // Dónde estamos: en qué dedo, o en qué sitio de la palma
  vec3 m = vec3(dot(q - muneca, lado), dot(q - muneca, arriba), dot(q - muneca, dentro));
  float dp = palma(q), df = 1e3;
  int f = 0;
  for (int i = 0; i < 5; i++) {
    int k = ${ALMOHADILLAS} + i * 3;
    float e = min(hueso(q, k), min(hueso(q, k + 1), hueso(q, k + 2)));
    if (e < df) { df = e; f = i; }
  }
  float esDedo = smoothstep(-.01, .03, dp - df);

  float manchas = ruido(m * 7.) * .6 + ruido(m * 19.) * .4;
  vec3 piel = mix(vec3(.60, .315, .20), vec3(.70, .40, .275), manchas);
  float rojo = 0., pliegue = 0., brillo = .34, unas = 0.;

  // La palma es más clara y rosada que el dorso
  float hacia = dot(n, dentro);
  piel = mix(piel, vec3(.76, .44, .34), smoothstep(-.2, .7, hacia) * .55);

  int k = ${ALMOHADILLAS} + f * 3;
  vec3 punta = B[k + 2].xyz, eje = normalize(punta - A[k + 2].xyz), dorso = una[f];
  float lomo = dot(n, dorso);
  for (int j = 0; j < 2; j++) { // las dos articulaciones del dedo
    if (f == 0 && j == 1) break;
    vec3 sitio = B[k + j].xyz;
    vec3 sigue = normalize(B[k + j].xyz - A[k + j].xyz + B[k + j + 1].xyz - A[k + j + 1].xyz);
    float s = dot(q - sitio, sigue), junto = exp(-dot(q - sitio, q - sitio) * 38.);
    float onda = (ruido(m * 30.) - .5) * .012;
    float abajo = raya(s + onda, .009) + .45 * raya(s + onda - .03, .007);
    float encima = (.5 + .5 * cos((s + onda) * 235.)) * raya(s, .035) * .28;
    pliegue += mix(abajo * .55 * (1. - smoothstep(-.6, .15, lomo)), encima, smoothstep(-.25, .25, lomo)) * junto * 1.5;
    rojo += junto * .30 * smoothstep(-.2, .6, lomo);
  }
  rojo += exp(-dot(q - punta, q - punta) * 42.) * .55;
  pliegue *= esDedo;

  // Rayas de la mano
  float enPalma = (1. - esDedo) * smoothstep(.25, .65, hacia);
  if (enPalma > 0.) {
    vec2 e = vec2((m.x + .44) / .40, (m.y - .18) / .52);
    float vida = raya((length(e) - 1.) * .42, .010) * smoothstep(.02, .2, m.y) * step(-.44, m.x);
    float cabeza = raya(m.y - (.66 - .34 * (m.x + .36) - .18 * (m.x + .36) * (m.x + .36)), .009) * (1. - smoothstep(.16, .34, m.x));
    float corazon = raya(m.y - (.64 + .22 * pow(max((.42 - m.x) / .54, 0.), 1.7)), .009) * smoothstep(-.22, -.08, m.x);
    pliegue += (vida + cabeza * .9 + corazon * .9) * enPalma * .75;
  }
  // Tendones del dorso, apenas
  float enDorso = (1. - esDedo) * smoothstep(.2, .8, -hacia);
  rojo += enDorso * .12 * ruido(m * vec3(9, 3, 3));
  float relieve = 0.;
  for (int i = 1; i < 5; i++) {
    vec3 nudo = A[${ALMOHADILLAS} + i * 3].xyz - muneca;
    float s = m.x - dot(nudo, lado) * (.25 + .75 * m.y / max(dot(nudo, arriba), .1));
    relieve += s * raya(s, .035);
  }
  n = normalize(n + lado * relieve * 11. * enDorso * smoothstep(.25, .5, m.y) * (1. - smoothstep(.85, 1., m.y)));

  // Uña
  vec3 dq = q - punta;
  float largo = B[k + 2].w;
  vec3 cruzado = normalize(cross(eje, dorso));
  vec2 u = vec2(dot(dq, cruzado) / (largo * .74), (dot(dq, eje) + largo * .42) / (largo * 1.24));
  float forma = pow(pow(abs(u.x), 3.) + pow(abs(u.y), 3.), 1. / 3.);
  // Solo en su dedo: si la punta toca la palma, la uña no se pinta también allí
  float suya = smoothstep(.25, .45, lomo) * (1. - smoothstep(.004, .012, hueso(q, k + 2)));
  unas = (1. - smoothstep(.93, 1.0, forma)) * suya;
  float borde = raya(forma - 1., .07) * suya;
  vec3 tinta = mix(vec3(.74, .36, .30), vec3(.80, .50, .43), 1. - smoothstep(-.80, -.55, u.y)); // lúnula
  tinta = mix(tinta, vec3(.84, .68, .58), smoothstep(.80, .86, u.y)); // filo

  piel = mix(piel, piel * vec3(1.12, .70, .66), clamp(rojo, 0., 1.) * .7);
  piel *= 1. - clamp(pliegue, 0., 1.) * vec3(.30, .44, .46);
  piel *= 1. - borde * .42;
  piel = mix(piel, tinta, unas);
  brillo = mix(brillo, .85, unas);

  // Poros: la piel no es lisa del todo
  if (unas < .5) {
    float e = .006, r0 = ruido(m * 70.);
    vec3 g = vec3(ruido((m + vec3(e, 0, 0)) * 70.), ruido((m + vec3(0, e, 0)) * 70.), ruido((m + vec3(0, 0, e)) * 70.)) - r0;
    n = normalize(n - (g.x * lado + g.y * arriba + g.z * dentro) * .16);
  }

  // Luz. La carne deja pasar algo de luz roja, por eso las sombras empiezan rojizas
  vec3 luz = normalize(vec3(-.55, .70, .62)), mira = -rayo, medio = normalize(luz + mira);
  float nl = dot(n, luz), nv = max(dot(n, mira), 0.), s = sombra(q + n * .012, luz);
  float hueco = clamp(.5 + .5 * mano(q + n * .10) / .10, 0., 1.) * clamp(.45 + .55 * mano(q + n * .25) / .25, 0., 1.);
  vec3 pasa = vec3(.42, .20, .14);
  vec3 directa = clamp((nl + pasa) / (1. + pasa), 0., 1.) * pow(vec3(s), vec3(.65, 1., 1.15));
  vec3 cielo = mix(vec3(.20, .165, .15), vec3(.40, .40, .41), n.y * .5 + .5);
  vec3 c = piel * (directa * vec3(2.25, 2.12, 1.98) + cielo * mix(vec3(.55, .30, .26), vec3(1), hueco));
  float canto = pow(1. - nv, 3.);
  c += canto * hueco * vec3(.17, .165, .16) * smoothstep(-.3, .6, dot(n, normalize(vec3(.8, .3, -.4))));
  float pulido = mix(26., 120., unas);
  c += brillo * pow(max(dot(n, medio), 0.), pulido) * max(nl, 0.) * s * .55;
  c += brillo * .10 * pow(max(dot(n, medio), 0.), 7.) * s;

  c = c / (1. + c * .32);
  c = pow(c, vec3(1. / 2.2));
  salida = vec4(c * cubre, cubre);
}`;

const V = {
  mas: (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k],
  resta: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  por: (a, k) => [a[0] * k, a[1] * k, a[2] * k],
  entre: (a, b, k) => a.map((v, i) => v + (b[i] - v) * k),
  punto: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cruz: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  unidad: (a) => V.por(a, 1 / (Math.hypot(...a) || 1)),
  // Lo que queda de `a` al quitarle lo que va en la dirección de `eje`
  sin: (a, eje) => V.unidad(V.mas(a, eje, -V.punto(a, eje))),
};
const limitar = (v, min, max) => Math.min(Math.max(v, min), max);

// Ejes de la palma a partir de la muñeca y los nudillos del índice y el meñique
function ejes(muneca, indice, corazon, anular, menique, signo) {
  const medio = V.por([indice, corazon, anular, menique].reduce((a, b) => V.mas(a, b)), 0.25);
  const y = V.unidad(V.resta(medio, muneca));
  const x = V.sin(V.resta(menique, indice), y);
  return [x, y, V.por(V.cruz(x, y), signo)];
}
const aEjes = (v, e) => e.map((eje) => V.punto(v, eje));
const deEjes = (v, e) => V.mas(V.mas(V.por(e[0], v[0]), e[1], v[1]), e[2], v[2]);
// Los nudillos del esqueleto no están centrados sobre la muñeca: se mide igual que en la cámara
const EJES_PROPIOS = ejes([0, 0, 0], ...NUDILLO, 1);

// ── Lo que una mano puede hacer y lo que no ──
//
// La cámara se inventa los dedos que no ve y a veces da la vuelta a la profundidad. Aquí se sigue la
// postura de la mano con memoria: cada dedo hace caso a la cámara según lo bien que se le vea, ninguna
// articulación va más deprisa de lo que puede, y ninguna dobla hacia donde no dobla.

const GIRO_MAXIMO = 15; // radianes por segundo que puede girar la mano
const DEDO_MAXIMO = 20; // y doblarse un dedo
const DEDOS_LARGOS = ["indice", "corazon", "anular", "menique"];

// Gira los ejes `a` hacia `b` como mucho `tope` radianes, y la parte `k` del camino
function girarHacia(a, b, k, tope) {
  // El giro que lleva de uno a otro, como eje y ángulo
  const r = [V.cruz(a[0], b[0]), V.cruz(a[1], b[1]), V.cruz(a[2], b[2])].reduce((s, v) => V.mas(s, v));
  const seno = Math.hypot(...r) / 2, coseno = (V.punto(a[0], b[0]) + V.punto(a[1], b[1]) + V.punto(a[2], b[2]) - 1) / 2;
  const total = Math.atan2(seno, coseno);
  if (total < 1e-5) return b;
  const eje = seno > 1e-4 ? V.unidad(r) : a[1]; // del revés del todo: sobre el eje del antebrazo
  const angulo = Math.min(total * k, tope);
  const s = Math.sin(angulo), c = Math.cos(angulo);
  const [x, y] = [a[0], a[1]].map((v) => V.mas(V.mas(V.por(v, c), V.cruz(eje, v), s), eje, V.punto(eje, v) * (1 - c)));
  const y2 = V.unidad(y), x2 = V.sin(x, y2);
  return [x2, y2, V.punto(V.cruz(a[0], a[1]), a[2]) > 0 ? V.cruz(x2, y2) : V.cruz(y2, x2)];
}
const entreEjes = (a, b) => Math.acos(limitar((V.punto(a[0], b[0]) + V.punto(a[1], b[1]) + V.punto(a[2], b[2]) - 1) / 2, -1, 1));

// Un dedo: cuánto se abre de lado y cuánto dobla cada articulación. Con el dedo doblado ya casi no
// se puede abrir, y la última articulación no dobla sola: acompaña a la de en medio.
function dedoPosible([lado, a, b, c], f) {
  a = limitar(a, -0.35, 1.6);
  b = limitar(b, 0.03, 1.9);
  c = limitar(c, Math.max(0.03, b * 0.25 - 0.05), Math.min(1.25, b * 0.75 + 0.25));
  const reposo = (f - 1) * 0.05, abre = 0.36 * (1 - 0.8 * limitar(a / 1.3, 0, 1));
  return [limitar(lado, reposo - abre, reposo + abre), a, b, c];
}

const PULGAR_EJE = V.unidad([-0.35, 0.65, 0.55]); // alrededor de aquí se mueve su base…
const PULGAR_ABRE = 0.85; // …como mucho esto
const haciaLaYema = (eje) => V.sin([0.75, 0.1, 0.55], eje);
// La dirección de un hueso que dobla como una bisagra respecto al anterior
function bisagra(previo, eje, min, max, deLado) {
  const y = haciaLaYema(previo), l = V.cruz(previo, y);
  const a = limitar(Math.atan2(V.punto(eje, y), V.punto(eje, previo)), min, max);
  const b = limitar(Math.asin(limitar(V.punto(eje, l), -1, 1)), -deLado, deLado);
  return V.mas(V.por(V.mas(V.por(previo, Math.cos(a)), y, Math.sin(a)), Math.cos(b)), l, Math.sin(b));
}
function pulgarPosible([a, b, c]) {
  const fuera = Math.acos(limitar(V.punto(a, PULGAR_EJE), -1, 1));
  if (fuera > PULGAR_ABRE) a = V.mas(V.por(PULGAR_EJE, Math.cos(PULGAR_ABRE)), V.sin(a, PULGAR_EJE), Math.sin(PULGAR_ABRE));
  b = bisagra(a, b, -0.2, 1.0, 0.25);
  return [a, b, bisagra(b, c, -0.3, 1.35, 0.12)];
}

// Lo que dice la cámara: de 21 puntos a ángulos, en los ejes de la propia palma
function medirPostura(p, e, alcances) {
  const girar = (v) => deEjes(aEjes(v, e), EJES_PROPIOS);
  const hacia = (i) => girar(V.unidad(V.resta(p[i + 1], p[i])));
  const palma = Math.hypot(...V.resta(p[9], p[0]));
  const dedos = NUDILLO.map((_, f) => {
    const i = 5 + f * 4;
    const d = [hacia(i), hacia(i + 1), hacia(i + 2)];
    const doblado = d.map((v) => Math.atan2(v[2], v[1]));
    const dobla = (a, b) => ((b - a + Math.PI * 2.5) % (Math.PI * 2)) - Math.PI * 0.5;
    // En profundidad la cámara ve los dedos cerrados a medio abrir. En la imagen plana sí se nota
    // que están recogidos (poco alcance): entonces se acaban de cerrar
    const cerrado = limitar((0.95 - alcances[f]) / 0.25, 0, 1) * 0.8;
    const cerrar = (angulo, tope) => Math.max(angulo, angulo + (tope - angulo) * cerrado);
    const lado = Math.asin(limitar(d[0][0], -1, 1));
    const [x, a, b, c] = dedoPosible([lado, doblado[0], dobla(doblado[0], doblado[1]), dobla(doblado[1], doblado[2])], f);
    return dedoPosible([x, cerrar(a, 1.35), cerrar(b, 1.75), cerrar(c, 0.95)], f);
  });
  return {
    dedos,
    pulgar: pulgarPosible([hacia(1), hacia(2), hacia(3)]),
    // Del dedo a la punta del pulgar, para cuando el pulgar cierra el puño
    separacion: [8, 12, 16, 20].map((i) => V.por(girar(V.resta(p[4], p[i])), 1 / palma)),
  };
}

// De 0 a 1, lo bien que se ve cada dedo (el pulgar, el último): tapado por otro dedo o por la palma, poco
function loQueSeVe(p) {
  const palma = Math.hypot(...V.resta(p[9], p[0]));
  const cadenas = [[5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20], [2, 3, 4]];
  const huesos = cadenas.flatMap((c, f) => c.slice(1).map((b, n) => [f, p[c[n]], p[b]]));
  // La palma, como unos cuantos huesos de la muñeca a los nudillos
  for (const n of [5, 9, 13, 17]) huesos.push([-1, p[0], p[n]]);
  const tapa = (q, f) => huesos.some(([de, a, b]) => {
    if (de === f) return false;
    const ab = V.resta(b, a), aq = V.resta(q, a);
    const h = limitar((aq[0] * ab[0] + aq[1] * ab[1]) / (ab[0] ** 2 + ab[1] ** 2 + 1e-12), 0, 1);
    const cerca = Math.hypot(aq[0] - ab[0] * h, aq[1] - ab[1] * h) < palma * (de < 0 ? 0.14 : 0.09);
    return cerca && q[2] - (a[2] + ab[2] * h) < -palma * 0.1; // más lejos de la cámara
  });
  return cadenas.map((c, f) => 1 - 0.4 * c.slice(-2).filter((i) => tapa(p[i], f)).length);
}

class Postura {
  constructor() {
    this.t = -1e9;
  }

  /** `mano` es la de Batuta; `ahora`, en milisegundos. */
  seguir({ mundo, lado, dedos, pinzas, juntos }, ahora) {
    const dt = (ahora - this.t) / 1000;
    this.t = ahora;
    const alcances = DEDOS_LARGOS.map((d) => dedos?.[d].alcance ?? 1);
    // Si Batuta da la pinza por cerrada, se dibuja cerrada
    const distancias = DEDOS_LARGOS.map((d) => (juntos === d ? 0.1 : (pinzas?.[d] ?? 1)));
    const derechos = mundo.map(([x, y, z]) => [x, -y, -z]); // hacia arriba y hacia quien mira
    const suyos = (p, signo) => ejes(p[0], p[5], p[9], p[13], p[17], signo);
    const voto = lado === "derecha" ? 1 : -1;

    if (dt > 0.5 || !this.ejes) {
      this.voto = voto * 0.15;
      this.signo = voto;
      this.espejo = 0;
      this.giro = 0;
      this.ejes = suyos(derechos, voto);
      Object.assign(this, medirPostura(derechos, this.ejes, alcances), { alcances, distancias });
      return this;
    }

    // Una mano derecha no se vuelve izquierda: para cambiar, la cámara tiene que insistir un buen rato
    this.voto = limitar(this.voto + voto * dt, -0.8, 0.8);
    const signo = this.voto < 0 ? -1 : 1;
    const cambia = signo !== this.signo;
    this.signo = signo;

    // Vista plana, una mano y la misma con la profundidad al revés se ven igual, y a veces la cámara
    // se equivoca de una a otra. Si de golpe se ha dado la vuelta y al revés encaja, es eso.
    let p = derechos, medidos = suyos(p, signo);
    const salto = entreEjes(this.ejes, medidos);
    if (!cambia && salto > 1 && this.espejo < 0.35) {
      const alReves = derechos.map(([x, y, z]) => [x, y, -z]);
      const otros = suyos(alReves, signo);
      if (entreEjes(this.ejes, otros) < salto * 0.6) [p, medidos] = [alReves, otros];
    }
    this.espejo = p === derechos ? 0 : this.espejo + dt;

    const antes = this.ejes;
    this.ejes = cambia ? medidos : girarHacia(antes, medidos, 1 - Math.exp(-dt / 0.045), GIRO_MAXIMO * dt);
    this.giro += (entreEjes(antes, medidos) / dt - this.giro) * (1 - Math.exp(-dt / 0.08));

    // Al girar la mano o verla de canto, los dedos que no se ven se quedan como estaban
    const deCanto = limitar(Math.abs(medidos[2][2]) / 0.35, 0.45, 1);
    const fiable = deCanto / (1 + (this.giro / 7) ** 2);
    const seVe = loQueSeVe(p).map((v) => Math.max(v * fiable, 0.07));
    const ritmo = (f) => 1 - Math.exp((-dt * seVe[f]) / 0.04);
    const medida = medirPostura(p, medidos, alcances);
    this.dedos = this.dedos.map((dedo, f) => {
      const tope = DEDO_MAXIMO * seVe[f] * dt;
      return dedoPosible(dedo.map((v, n) => v + limitar((medida.dedos[f][n] - v) * ritmo(f), -tope, tope)), f);
    });
    this.pulgar = pulgarPosible(this.pulgar.map((v, n) => V.unidad(V.entre(v, medida.pulgar[n], Math.min(ritmo(4), DEDO_MAXIMO * seVe[4] * dt)))));
    const k = 1 - Math.exp(-dt / 0.05);
    this.separacion = this.separacion.map((v, f) => V.entre(v, medida.separacion[f], ritmo(f)));
    this.alcances = this.alcances.map((v, f) => v + (alcances[f] - v) * ritmo(f));
    this.distancias = V.entre(this.distancias, distancias, k);
    return this;
  }
}

// De la postura a los huesos: dónde va cada uno, en los ejes de la palma, y hacia dónde mira su yema
function colocarHuesos(postura) {
  const dedos = postura.dedos.map(([lado, a, b, c], f) => {
    const angulos = [a, a + b, a + b + c];
    return { ...extender(f, lado, angulos), lado, angulos };
  });
  const puntos = [PULGAR.base];
  postura.pulgar.forEach((eje, n) => puntos.push(V.mas(puntos[n], eje, PULGAR.huesos[n])));
  juntarPulgar(puntos, dedos, postura);
  const ultimo = V.unidad(V.resta(puntos[3], puntos[2]));
  const previo = V.unidad(V.resta(puntos[2], puntos[1]));
  // La yema del pulgar mira hacia donde dobla; si está recto, hacia el índice y la palma
  const yema = V.sin(V.mas([0.75, 0.1, 0.55], V.resta(ultimo, previo), 1.6), ultimo);
  dedos.unshift({ puntos, yemas: [0, 1, 2].map((n) => V.sin(yema, V.unidad(V.resta(puntos[n + 1], puntos[n])))) });
  return dedos;
}

// Los tres huesos de un dedo, a partir de lo doblada que va cada articulación (acumulado)
function extender(f, lado, angulos) {
  const puntos = [NUDILLO[f]], yemas = [];
  angulos.forEach((a, n) => {
    const eje = [Math.sin(lado), Math.cos(lado) * Math.cos(a), Math.cos(lado) * Math.sin(a)];
    puntos.push(V.mas(puntos[n], eje, FALANGES[f][n]));
    yemas.push(V.sin([0, -Math.sin(a), Math.cos(a)], eje));
  });
  return { puntos, yemas };
}

// Si el pulgar está cerca de un dedo, se tocan en el sitio justo. La profundidad de la cámara los
// separa aunque estén juntos, así que aquí manda la distancia medida por Batuta, que ya lo tiene en
// cuenta: el dedo se curva lo necesario para que el pulgar llegue, y entre los dos cierran el círculo.
const CURVADO = [1.2, 2.1, 2.6];
const LLEGA = 0.98; // palmas que alcanza el pulgar sin quedarse tieso
function juntarPulgar(puntos, dedos, { distancias, alcances, separacion }) {
  const f = distancias.indexOf(Math.min(...distancias));
  const fuerza = limitar((0.36 - distancias[f]) / 0.14, 0, 1);
  if (!fuerza) return;
  const dedo = dedos[f];
  // En el puño el pulgar no toca la yema, sino el dedo por fuera: ahí se respeta de qué lado está
  const recogido = limitar((0.9 - alcances[f]) / 0.15, 0, 1);
  const porFuera = V.mas(V.por(dedo.yemas[2], 0.12), separacion[f], 0.5);
  const contacto = (d) => {
    const hueco = V.por(d.yemas[2], 0.125 + Math.max(distancias[f] - 0.22, 0) * 0.8);
    return V.mas(d.puntos[3], V.entre(hueco, porFuera, recogido));
  };
  const curvar = (q) => extender(f, dedo.lado, V.entre(dedo.angulos, CURVADO, q));
  const lejos = (d) => Math.hypot(...V.resta(contacto(d), puntos[0]));
  let q = 0;
  if (lejos(dedo) > LLEGA) {
    let hasta = 1;
    for (let n = 0; n < 8; n++) {
      const medio = (q + hasta) / 2;
      if (lejos(curvar(medio)) > LLEGA) q = medio;
      else hasta = medio;
    }
    q = hasta;
  }
  Object.assign(dedo, curvar(q * fuerza));
  const meta = V.entre(puntos[3], contacto(dedo), fuerza);
  for (let vuelta = 0; vuelta < 15; vuelta++) {
    for (let n = 2; n >= 0; n--) {
      const a = V.unidad(V.resta(puntos[3], puntos[n])), b = V.unidad(V.resta(meta, puntos[n]));
      const eje = V.cruz(a, b), coseno = V.punto(a, b);
      for (let k = n + 1; k < 4; k++) {
        const v = V.resta(puntos[k], puntos[n]);
        const girado = V.mas(V.mas(V.por(v, coseno), V.cruz(eje, v)), eje, V.punto(eje, v) / (1 + coseno + 1e-6));
        puntos[k] = V.mas(puntos[n], girado);
      }
    }
    // Tampoco para llegar al dedo dobla por donde no puede
    const rectos = pulgarPosible([0, 1, 2].map((n) => V.unidad(V.resta(puntos[n + 1], puntos[n]))));
    rectos.forEach((eje, n) => (puntos[n + 1] = V.mas(puntos[n], eje, PULGAR.huesos[n])));
  }
}

class ManoReal {
  ALTO = 1.3; // «palmas» que caben de media altura

  constructor(lienzo) {
    this.lienzo = lienzo;
    const gl = (this.gl = lienzo.getContext("webgl2", { premultipliedAlpha: true, antialias: false }));
    if (!gl) throw new Error("Este navegador no tiene WebGL 2");
    const pieza = (tipo, texto) => {
      const p = gl.createShader(tipo);
      gl.shaderSource(p, texto);
      gl.compileShader(p);
      return p;
    };
    const programa = gl.createProgram();
    const piezas = [pieza(gl.VERTEX_SHADER, VERTICES), pieza(gl.FRAGMENT_SHADER, PIXELES)];
    for (const p of piezas) gl.attachShader(programa, p);
    gl.linkProgram(programa);
    if (!gl.getProgramParameter(programa, gl.LINK_STATUS)) {
      throw new Error(piezas.map((p) => gl.getShaderInfoLog(p)).join("\n") || gl.getProgramInfoLog(programa));
    }
    gl.useProgram(programa);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(gl.getAttribLocation(programa, "v"), 2, gl.FLOAT, false, 0, 0);
    this.sitio = Object.fromEntries(
      ["A", "B", "C", "Q", "E", "una", "arriba", "lado", "dentro", "muneca", "tam", "alto"].map((n) => [n, gl.getUniformLocation(programa, n)]),
    );
    this.postura = new Postura();
  }

  borrar() {
    this.gl.clearColor(0, 0, 0, 0);
    this.gl.clear(this.gl.COLOR_BUFFER_BIT);
  }

  dibujar(mano, vuelta, ahora) {
    const postura = this.postura.seguir(mano, ahora);
    const dedos = colocarHuesos(postura);
    const s = Math.sin(vuelta), c = Math.cos(vuelta);
    const e = postura.ejes.map(([x, y, z]) => [x * c - z * s, y, x * s + z * c]);

    // De los ejes de la palma a los de la pantalla, con la mano centrada
    const girar = (v) => deEjes(aEjes(v, EJES_PROPIOS), e);
    const centro = V.mas(girar([0, 0.95, 0]), [0, 0.1, 0]);
    const en = (v) => V.resta(girar(v), centro);

    const A = [], B = [], C = [], Q = [], E = [], unas = [];
    const hueso = (p1, r1, p2, r2, yema = [0, 0, 1], bulto = 0) => {
      A.push(...en(p1), r1);
      B.push(...en(p2), r2);
      C.push(...girar(yema), bulto);
    };
    const placa = (r, a, b, c, d) => {
      // Las cuatro esquinas tienen que estar en un plano, o se verían las costuras
      const n = V.unidad(V.cruz(V.resta(b, a), V.resta(c, a)));
      const plana = V.mas(d, n, -V.punto(V.resta(d, a), n));
      for (const v of [a, b, c, plana]) Q.push(...en(v), r);
    };

    const pulgar = dedos[0].puntos;
    placa(0.118, [-0.13, 0.05, 0], [0.03, 0.03, 0], [-0.005, 0.95, 0], [-0.25, 0.9, 0]);
    placa(0.118, [0.03, 0.03, 0], [0.15, 0.07, 0], [0.385, 0.77, 0], [-0.005, 0.95, 0]);
    const [bajo, alto] = [V.entre(pulgar[0], pulgar[1], 0.3), V.entre(pulgar[0], pulgar[1], 0.95)];
    const indice = [-0.25, 0.8, 0.03];
    placa(0.05, bajo, alto, indice, V.entre(indice, bajo, 0.5));
    placa(0.15, [-0.11, 0.0, 0.01], [0.12, 0.0, 0.01], [0.16, -1.2, 0], [-0.15, -1.2, 0]);
    // Almohadillas: la del pulgar, la del canto y la de debajo de los dedos
    hueso([-0.1, 0.2, 0.07], 0.12, V.mas(V.entre(pulgar[0], pulgar[1], 0.72), [0.03, 0, 0.02]), 0.115);
    hueso([0.17, 0.2, 0.06], 0.105, [0.31, 0.62, 0.065], 0.09);
    hueso([-0.22, 0.95, 0.055], 0.08, [0.36, 0.83, 0.075], 0.075);

    dedos.forEach(({ puntos, yemas }, f) => {
      const grosor = f ? GROSOR[f - 1] : PULGAR.grosor;
      for (let n = 0; n < 3; n++) {
        hueso(puntos[n], grosor[n], puntos[n + 1], grosor[n + 1], yemas[n], f || n ? [0.006, 0.006, 0.011][n] : 0);
      }
      unas.push(...girar(V.por(yemas[2], -1)));
      const medio = V.entre(V.entre(puntos[0], puntos[3], 0.5), V.entre(puntos[1], puntos[2], 0.5), 0.5);
      // Con margen para la carne y para lo que se funde con la palma (en el pulgar, también la piel)
      const dentroDe = f ? puntos : [...puntos, indice];
      E.push(...en(medio), Math.max(...dentroDe.map((v) => Math.hypot(...V.resta(v, medio)))) + (f ? 0.2 : 0.29));
    });
    const [lado, arriba, dentro] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map(girar);

    const { gl, sitio, lienzo } = this;
    gl.viewport(0, 0, lienzo.width, lienzo.height);
    this.borrar();
    gl.uniform4fv(sitio.A, A);
    gl.uniform4fv(sitio.B, B);
    gl.uniform4fv(sitio.C, C);
    gl.uniform4fv(sitio.Q, Q);
    gl.uniform4fv(sitio.E, E);
    gl.uniform3fv(sitio.una, unas);
    gl.uniform3fv(sitio.arriba, arriba);
    gl.uniform3fv(sitio.lado, lado);
    gl.uniform3fv(sitio.dentro, dentro);
    gl.uniform3fv(sitio.muneca, en([0, 0, 0]));
    gl.uniform2f(sitio.tam, lienzo.width, lienzo.height);
    gl.uniform1f(sitio.alto, this.ALTO);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}
