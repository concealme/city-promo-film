"""Measure the silhouette of a full-width subject on a plain background."""

import numpy as np

from timeline import profile_score, write


def sample_profile(plate):
    h, w = plate.shape[:2]
    bg = np.median(plate[: h // 5 : 5, ::5], axis=(0, 1))
    result = []
    for i in range(1, 10):
        center = round(w * i / 10)
        band = plate[:, center - 2 : center + 3]
        edge = np.median(np.max(np.abs(band - bg), axis=-1), axis=1) > 32
        indices = np.flatnonzero(edge[:-2] & edge[1:-1] & edge[2:])
        result.append(round(100 * int(indices[0]) / h, 1) if len(indices) else None)
    return result


def measure(renderer, out):
    report = []
    previous = None
    for i, shot in enumerate(renderer.shots):
        row = shot.data
        if "profile" not in row:
            continue
        # Evaluate both sides of the actual cut without titles, after local motion.
        entry = sample_profile(renderer.clean(i, 0))
        profile = sample_profile(renderer.clean(i, shot.still))
        exit_profile = sample_profile(renderer.clean(i, row["frames"] - 1))
        measured = {"id": shot.key, "planned": row["profile"], "measured": profile}
        measured.update(entry=entry, exit=exit_profile)
        if None in profile + entry + exit_profile:
            measured["review"] = "存在无法辨识的边缘，请手动定位"
        else:
            measured["to_plan"] = round(profile_score(row["profile"], profile), 3)
            if previous and previous[0] == shot.start and None not in previous[1]:
                measured["to_previous"] = round(profile_score(previous[1], entry), 3)
            if min(measured["to_plan"], measured.get("to_previous", 1)) < 0.6:
                measured["review"] = "检查取景和主体轮廓，复核前暂缓成片"
        previous = (shot.end, exit_profile)
        report.append(measured)
    write(out / "profiles.json", report)
    return report
