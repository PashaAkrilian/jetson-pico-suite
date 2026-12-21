from collections import deque
import math


class RollingAnomalyDetector:
    def __init__(self, window_size=20, z_threshold=2.5, warn_temp=60.0, crit_temp=75.0):
        self.window = deque(maxlen=window_size)
        self.z_threshold = z_threshold
        self.warn_temp = warn_temp
        self.crit_temp = crit_temp

    def evaluate(self, value):
        if value is None:
            return "OK", 0, None, "missing_value"

        reasons = []
        severity = 0
        z_score = None

        if len(self.window) >= 5:
            mean = sum(self.window) / len(self.window)
            var = sum((x - mean) ** 2 for x in self.window) / len(self.window)
            std = math.sqrt(var)
            if std > 1e-6:
                z_score = round((value - mean) / std, 2)
                if abs(z_score) >= self.z_threshold:
                    reasons.append(f"z_score={z_score}")
                    severity = max(severity, 1)

        if value >= self.crit_temp:
            reasons.append(f"temp>={self.crit_temp}")
            severity = 2
        elif value >= self.warn_temp:
            reasons.append(f"temp>={self.warn_temp}")
            severity = max(severity, 1)

        self.window.append(value)

        if severity >= 2:
            mode = "CRIT"
        elif severity == 1:
            mode = "WARN"
        else:
            mode = "OK"

        is_anomaly = 1 if reasons else 0
        return mode, is_anomaly, z_score, ";".join(reasons) if reasons else "normal"
