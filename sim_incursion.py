import numpy as np
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.collections import LineCollection
from matplotlib.patches import RegularPolygon

# --- Simulation Parameters ---
N_PER_WORLD = 220
TOTAL_N = N_PER_WORLD * 2
TRAIL_LEN = 8
G = 1.0
SOFTENING = 0.30
DT = 0.025
STEPS = 900
AUTO_DOOM_TIME = 4.0

# --- Colors ---
C_616 = np.array([0.22, 0.74, 0.97, 0.92])    # Electric Blue (Earth-616)
C_828 = np.array([0.96, 0.25, 0.37, 0.92])    # Crimson (Earth-828)
C_EMERALD = np.array([0.06, 0.85, 0.50, 0.98])# Classic Doom Emerald
C_GOLD = np.array([0.99, 0.92, 0.55, 1.00])   # God Emperor Gold
C_WHITE = np.array([0.97, 0.98, 1.00, 1.00])  # Radiant White

# --- State Dictionary (clean hot-reset) ---
state = {}

def create_world(center, vel, radius, n_particles, core_mass=16.0):
    angles = np.random.uniform(0, 2 * np.pi, n_particles)
    r = radius * np.sqrt(np.random.uniform(0.18, 1.0, n_particles))
    pos = np.column_stack((center[0] + r * np.cos(angles),
                           center[1] + r * np.sin(angles)))
    v_mag = np.sqrt(G * core_mass / np.sqrt(r**2 + SOFTENING**2))
    v = np.column_stack((vel[0] - v_mag * np.sin(angles),
                         vel[1] + v_mag * np.cos(angles)))
    return pos, v

def compute_acc(p, cp, cm, d_mass):
    acc = np.zeros_like(p)
    for i in range(len(cp)):
        diff = cp[i] - p
        dist_sq = np.sum(diff**2, axis=1, keepdims=True) + SOFTENING**2
        acc += G * cm[i] * diff / (dist_sq ** 1.5)
    if d_mass > 0.0:
        diff_d = -p
        dist_sq_d = np.sum(diff_d**2, axis=1, keepdims=True) + (SOFTENING * 1.4)**2
        acc += G * d_mass * diff_d / (dist_sq_d ** 1.5)
    return acc

def compute_core_acc(cp, cm, d_mass):
    diff_0 = cp[1] - cp[0]
    dist_sq = np.sum(diff_0**2) + SOFTENING**2
    f = G * diff_0 / (dist_sq ** 1.5)
    c_acc = np.array([cm[1] * f, -cm[0] * f])
    if d_mass > 0.0:
        for i in range(2):
            diff_d = -cp[i]
            d2 = np.sum(diff_d**2) + (SOFTENING * 1.5)**2
            c_acc[i] += G * d_mass * diff_d / (d2 ** 1.5)
    return c_acc

def compute_total_energy(p, v, cp, cm, d_mass):
    # Kinetic energy of all particles (unit mass = 1)
    K = 0.5 * np.sum(v**2)
    # Potential energy from cores + Doom
    U = 0.0
    for i in range(len(cp)):
        r = np.sqrt(np.sum((cp[i] - p)**2, axis=1) + SOFTENING**2)
        U -= np.sum(G * cm[i] / r)
    if d_mass > 0.0:
        r_d = np.sqrt(np.sum(p**2, axis=1) + (SOFTENING * 1.4)**2)
        U -= np.sum(G * d_mass / r_d)
    return K, U, K + U

def warp_grid(gx, gy, cp, cm, d_mass):
    dx = np.zeros_like(gx)
    dy = np.zeros_like(gy)
    for i in range(2):
        rx = cp[i, 0] - gx
        ry = cp[i, 1] - gy
        r2 = rx**2 + ry**2 + 1.8
        pull = 0.055 * cm[i] / r2
        dx += rx * pull
        dy += ry * pull
    if d_mass > 0.0:
        rx = -gx
        ry = -gy
        r2 = rx**2 + ry**2 + 2.2
        pull = 0.048 * d_mass / r2
        dx += rx * pull
        dy += ry * pull
    return gx + dx, gy + dy

def reset_sim():
    np.random.seed(None)
    p616, v616 = create_world([-4.5, 1.4], [0.88, -0.18], 1.7, N_PER_WORLD)
    p828, v828 = create_world([4.5, -1.4], [-0.88, 0.18], 1.7, N_PER_WORLD)
    cp = np.array([[-4.5, 1.4], [4.5, -1.4]])
    cv = np.array([[0.88, -0.18], [-0.88, 0.18]])
    cm = np.array([16.0, 16.0])
    pos = np.vstack((p616, p828))
    vel = np.vstack((v616, v828))

    state.update({
        "pos": pos,
        "vel": vel,
        "core_pos": cp,
        "core_vel": cv,
        "core_mass": cm,
        "acc": compute_acc(pos, cp, cm, 0.0),
        "core_acc": compute_core_acc(cp, cm, 0.0),
        "trail": np.repeat(pos[np.newaxis, :, :], TRAIL_LEN, axis=0),
        "frame": 0,
        "doom_active": False,
        "god_emperor": False,
        "doom_mass": 0.0,
        "doom_target": 48.0,
        "shock_r": 0.1,
        "shock_active": False,
        "shake": 0,
        "show_grid": True,
        "t_hist": [],
        "k_hist": [],
        "u_hist": [],
        "e_hist": [],
    })
    print("\n[TVA] NEW INCURSION TIMELINE INITIALIZED...")
    print("[KEYS] [SPACE] Sovereign Doom | [D] God Emperor | [G] Grid | [R] Reset\n")

base_colors = np.zeros((TOTAL_N, 4))
base_colors[:N_PER_WORLD] = C_616
base_colors[N_PER_WORLD:] = C_828

reset_sim()

def trigger_doom(reason="MANUAL OVERRIDE"):
    if not state["doom_active"]:
        state["doom_active"] = True
        state["shock_active"] = True
        state["shock_r"] = 0.2
        state["shake"] = 12
        print(f"[DOOM] >>> {reason} // WORLD HEART ONLINE <<<")
        print("[DOOM] I WILL SAVE WHAT REMAINS. FORGING BATTLEWORLD...")

def toggle_god_emperor():
    if not state["doom_active"]:
        trigger_doom("GOD EMPEROR ASCENSION")
    state["god_emperor"] = not state["god_emperor"]
    if state["god_emperor"]:
        state["doom_target"] = 72.0
        state["shock_active"] = True
        state["shock_r"] = 0.2
        state["shake"] = 14
        print("[GOD EMPEROR] >>> REALITY STITCHED // WHITE-GOLD OVERRIDE ACTIVE <<<")
    else:
        state["doom_target"] = 48.0
        print("[DOOM] >>> REVERTED TO SOVEREIGN EMERALD MODE <<<")

# --- Figure Layout: Simulation + Live Energy Telemetry ---
fig = plt.figure(figsize=(13.2, 7.6), facecolor="#030408")
gs = fig.add_gridspec(1, 2, width_ratios=[1.45, 1.0], wspace=0.14)

ax = fig.add_subplot(gs[0], facecolor="#030408")
ax.set_xlim(-9.5, 9.5)
ax.set_ylim(-9.5, 9.5)
ax.set_aspect("equal")
ax.axis("off")

ax_e = fig.add_subplot(gs[1], facecolor="#070A12")
ax_e.set_title("SYSTEM ENERGY TELEMETRY (VELOCITY VERLET)", color="#CBD5E1",
               fontsize=9.5, fontfamily="monospace", pad=10)
ax_e.tick_params(colors="#64748B", labelsize=8)
for spine in ax_e.spines.values():
    spine.set_color("#1E293B")
ax_e.grid(color="#1E293B", linestyle=":", linewidth=0.7)
ax_e.set_xlabel("SIMULATION TIME (T)", color="#64748B", fontsize=8.5, fontfamily="monospace")
ax_e.set_ylabel("ENERGY (K, U, E_tot)", color="#64748B", fontsize=8.5, fontfamily="monospace")

line_k, = ax_e.plot([], [], color="#38BDF8", lw=1.4, label="Kinetic (K)")
line_u, = ax_e.plot([], [], color="#F43F5E", lw=1.4, label="Potential (U)")
line_e, = ax_e.plot([], [], color="#10B981", lw=1.8, label="Total (K+U)")
ax_e.legend(loc="upper right", facecolor="#0B1120", edgecolor="#1E293B",
            labelcolor="#E2E8F0", fontsize=8)

# Spacetime Grid
grid_vals = np.linspace(-9, 9, 15)
GX, GY = np.meshgrid(grid_vals, grid_vals)
h_lines = [ax.plot([], [], color="#1E293B", lw=0.7, alpha=0.55, zorder=1)[0] for _ in range(len(grid_vals))]
v_lines = [ax.plot([], [], color="#1E293B", lw=0.7, alpha=0.55, zorder=1)[0] for _ in range(len(grid_vals))]

# Trails & Arcane Tethers
trail_lc = LineCollection([], linewidths=0.95, zorder=2)
ax.add_collection(trail_lc)
tether_lc = LineCollection([], colors="#34D399", linewidths=1.5, alpha=0.0, zorder=3)
ax.add_collection(tether_lc)

# Particles & Cores
sc_particles = ax.scatter([], [], s=12, zorder=4)
sc_cores = ax.scatter([], [], s=135, color="#F8FAFC", edgecolors="#38BDF8", linewidths=1.8, zorder=5)

# Doctor Doom Himself (Armored Core + Cloak Aura + Rotating Hex Sigil)
sc_doom = ax.scatter([], [], s=0, color="#10B981", edgecolors="#FEF08A", linewidths=2.2, zorder=7)
doom_aura = plt.Circle((0, 0), 1.35, fill=False, linestyle="--", edgecolor="#10B981", lw=1.4, alpha=0.0, zorder=5)
ax.add_patch(doom_aura)
doom_hex = RegularPolygon((0, 0), numVertices=6, radius=0.9, orientation=0.0,
                          fill=False, edgecolor="#34D399", lw=1.6, alpha=0.0, zorder=6)
ax.add_patch(doom_hex)
shockwave = plt.Circle((0, 0), 0.1, fill=False, edgecolor="#10B981", lw=2.6, alpha=0.0, zorder=4)
ax.add_patch(shockwave)

# HUD Overlays
hud_top = ax.text(0.02, 0.95, "", transform=ax.transAxes, color="#10B981",
                  fontsize=10, fontfamily="monospace", fontweight="bold")
hud_sub = ax.text(0.02, 0.91, "", transform=ax.transAxes, color="#94A3B8",
                  fontsize=8.2, fontfamily="monospace")
doom_label = ax.text(0, -1.95, "", color="#A7F3D0", fontsize=8.0,
                     fontfamily="monospace", ha="center", fontweight="bold", zorder=8)
hud_hint = ax.text(0.02, 0.02, "[SPACE] DOOM  |  [D] GOD EMPEROR  |  [G] GRID  |  [R] RESET",
                   transform=ax.transAxes, color="#64748B", fontsize=8, fontfamily="monospace")

def on_key(event):
    if event.key == " ":
        trigger_doom("SPACEBAR OVERRIDE")
    elif event.key in ("d", "D"):
        toggle_god_emperor()
    elif event.key in ("g", "G"):
        state["show_grid"] = not state["show_grid"]
    elif event.key in ("r", "R"):
        reset_sim()
        sc_doom.set_sizes([0])
        doom_aura.set_alpha(0.0)
        doom_hex.set_alpha(0.0)
        tether_lc.set_alpha(0.0)
        shockwave.set_alpha(0.0)
        doom_label.set_text("")

fig.canvas.mpl_connect("key_press_event", on_key)

def update(_):
    f = state["frame"]
    t = f * DT
    state["frame"] += 1

    if not state["doom_active"] and t >= AUTO_DOOM_TIME:
        trigger_doom("AUTO ROCHE BREACH")

    if state["doom_active"] and state["doom_mass"] < state["doom_target"]:
        state["doom_mass"] = min(state["doom_target"], state["doom_mass"] + 1.5)
    elif state["doom_active"] and state["doom_mass"] > state["doom_target"]:
        state["doom_mass"] = max(state["doom_target"], state["doom_mass"] - 1.5)

    # Velocity Verlet Integration
    pos = state["pos"]
    vel = state["vel"]
    cp = state["core_pos"]
    cv = state["core_vel"]
    cm = state["core_mass"]
    dm = state["doom_mass"]

    pos += vel * DT + 0.5 * state["acc"] * DT**2
    cp += cv * DT + 0.5 * state["core_acc"] * DT**2

    if state["doom_active"]:
        drag = 0.992 if state["god_emperor"] else 0.994
        vel *= drag
        cv *= 0.985

    new_acc = compute_acc(pos, cp, cm, dm)
    new_c_acc = compute_core_acc(cp, cm, dm)

    vel += 0.5 * (state["acc"] + new_acc) * DT
    cv += 0.5 * (state["core_acc"] + new_c_acc) * DT
    state["acc"], state["core_acc"] = new_acc, new_c_acc

    # Soft containment boundary when Doom is active so Battleworld stays dense
    if state["doom_active"]:
        dists = np.linalg.norm(pos, axis=1)
        escaped = dists > 9.0
        if np.any(escaped):
            vel[escaped] -= 0.15 * pos[escaped] / (dists[escaped, np.newaxis] + 1e-5)

    # Trail Buffer
    state["trail"] = np.roll(state["trail"], -1, axis=0)
    state["trail"][-1] = pos
    segs = np.stack((state["trail"][:-1], state["trail"][1:]), axis=2).reshape(-1, 2, 2)
    trail_lc.set_segments(segs)

    # Dynamic Color Shift
    dist_origin = np.linalg.norm(pos, axis=1)
    colors = base_colors.copy()
    salvaged = 0
    if state["doom_active"]:
        primary_col = C_GOLD if state["god_emperor"] else C_EMERALD
        inner_col = C_WHITE if state["god_emperor"] else C_GOLD
        blend = np.clip(1.0 - (dist_origin / 4.5), 0.0, 1.0)[:, np.newaxis]
        inner = np.clip(1.0 - (dist_origin / 1.9), 0.0, 1.0)[:, np.newaxis]
        colors = colors * (1 - blend) + primary_col * blend
        colors = colors * (1 - inner) + inner_col * inner
        salvaged = int(np.sum(dist_origin < 4.0))

    trail_colors = np.tile(colors, (TRAIL_LEN - 1, 1))
    fade = np.repeat(np.linspace(0.06, 0.45, TRAIL_LEN - 1), TOTAL_N)
    trail_colors[:, 3] *= fade
    trail_lc.set_color(trail_colors)

    sc_particles.set_offsets(pos)
    sc_particles.set_color(colors)
    sc_cores.set_offsets(cp)

    # Doom Visuals (Body, Aura, Rotating Hex Sigil & Arcane Tethers)
    if state["doom_active"]:
        accent = "#FEF08A" if state["god_emperor"] else "#10B981"
        edge = "#FFFFFF" if state["god_emperor"] else "#FEF08A"
        sc_doom.set_offsets([[0, 0]])
        sc_doom.set_sizes([280 + 45 * np.sin(f * 0.25)])
        sc_doom.set_facecolor(accent)
        sc_doom.set_edgecolor(edge)

        doom_aura.set_radius(1.3 + 0.24 * np.sin(f * 0.18))
        doom_aura.set_edgecolor(accent)
        doom_aura.set_alpha(0.70)

        doom_hex.set_radius(0.95 + 0.12 * np.cos(f * 0.15))
        doom_hex.orientation = f * 0.04
        doom_hex.set_edgecolor(edge)
        doom_hex.set_alpha(0.85)

        tethers = np.array([[cp[0], [0.0, 0.0]], [cp[1], [0.0, 0.0]]])
        tether_lc.set_segments(tethers)
        tether_lc.set_color(accent)
        tether_lc.set_alpha(0.42)

        doom_label.set_text("GOD EMPEROR DOOM" if state["god_emperor"] else "VICTOR VON DOOM // SOVEREIGN")
        doom_label.set_color("#FEF9C3" if state["god_emperor"] else "#A7F3D0")

    # Shockwave Ring
    if state["shock_active"]:
        state["shock_r"] += 0.42
        shockwave.set_radius(state["shock_r"])
        shockwave.set_edgecolor("#FEF08A" if state["god_emperor"] else "#10B981")
        shockwave.set_alpha(max(0.0, 1.0 - state["shock_r"] / 9.5))
        if state["shock_r"] > 9.5:
            state["shock_active"] = False

    # Camera Shake
    if state["shake"] > 0:
        jx = np.random.uniform(-0.22, 0.22)
        jy = np.random.uniform(-0.22, 0.22)
        ax.set_xlim(-9.5 + jx, 9.5 + jx)
        ax.set_ylim(-9.5 + jy, 9.5 + jy)
        state["shake"] -= 1
    else:
        ax.set_xlim(-9.5, 9.5)
        ax.set_ylim(-9.5, 9.5)

    # Spacetime Grid
    if state["show_grid"]:
        wx, wy = warp_grid(GX, GY, cp, cm, dm)
        g_col = "#713F12" if state["god_emperor"] else ("#065F46" if state["doom_active"] else "#1E293B")
        for i in range(len(grid_vals)):
            h_lines[i].set_data(wx[i, :], wy[i, :])
            h_lines[i].set_color(g_col)
            h_lines[i].set_alpha(0.6)
            v_lines[i].set_data(wx[:, i], wy[:, i])
            v_lines[i].set_color(g_col)
            v_lines[i].set_alpha(0.6)
    else:
        for i in range(len(grid_vals)):
            h_lines[i].set_alpha(0.0)
            v_lines[i].set_alpha(0.0)

    # Energy Telemetry Update
    K, U, E = compute_total_energy(pos, vel, cp, cm, dm)
    state["t_hist"].append(t)
    state["k_hist"].append(K)
    state["u_hist"].append(U)
    state["e_hist"].append(E)
    if len(state["t_hist"]) > 240:
        state["t_hist"] = state["t_hist"][-240:]
        state["k_hist"] = state["k_hist"][-240:]
        state["u_hist"] = state["u_hist"][-240:]
        state["e_hist"] = state["e_hist"][-240:]

    line_k.set_data(state["t_hist"], state["k_hist"])
    line_u.set_data(state["t_hist"], state["u_hist"])
    line_e.set_data(state["t_hist"], state["e_hist"])
    ax_e.relim()
    ax_e.autoscale_view()

    # HUD Text
    sep = np.linalg.norm(cp[1] - cp[0])
    if state["god_emperor"]:
        hud_top.set_text(f"GOD EMPEROR BATTLEWORLD // MASS: {dm:.1f} | T={t:.2f}")
        hud_top.set_color("#FEF08A")
        hud_sub.set_text(f"SALVAGED: {salvaged}/{TOTAL_N}  |  CORE SEP: {sep:.2f}  |  REALITY STITCHED")
    elif state["doom_active"]:
        hud_top.set_text(f"BATTLEWORLD // WORLD HEART: {dm:.1f} | T={t:.2f}")
        hud_top.set_color("#34D399")
        hud_sub.set_text(f"SALVAGED: {salvaged}/{TOTAL_N}  |  CORE SEP: {sep:.2f}")
    else:
        hud_top.set_text(f"INCURSION ACTIVE // T={t:.2f} | CORE SEP={sep:.2f}")
        hud_top.set_color("#38BDF8")
        hud_sub.set_text("STATUS: ROCHE LIMIT APPROACH  |  EARTH-616 vs EARTH-828")

    return (h_lines + v_lines + [trail_lc, tether_lc, sc_particles, sc_cores,
            sc_doom, doom_aura, doom_hex, shockwave, hud_top, hud_sub, doom_label,
            line_k, line_u, line_e])

ani = FuncAnimation(fig, update, interval=24, blit=False, cache_frame_data=False)
plt.subplots_adjust(left=0.02, right=0.97, top=0.93, bottom=0.08)
plt.show()