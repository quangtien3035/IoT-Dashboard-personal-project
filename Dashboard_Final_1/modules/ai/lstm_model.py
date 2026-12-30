"""LSTM một lớp viết bằng NumPy (BPTT + Adam).

Đầu vào: WINDOW giờ [nhiệt độ chuẩn hóa, sin(giờ), cos(giờ)].
Đầu ra: độ lệch nhiệt độ của HORIZON giờ tới so với giờ cuối cùng.
"""
import numpy as np


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


class LSTMRegressor:
    def __init__(self, inputs=3, hidden=24, outputs=6, seed=7):
        rng = np.random.default_rng(seed)
        self.hidden = hidden
        scale = 1.0 / np.sqrt(inputs + hidden)
        self.params = {
            "W": rng.normal(0, scale, (inputs + hidden, 4 * hidden)),
            "b": np.zeros(4 * hidden),
            "V": rng.normal(0, 1.0 / np.sqrt(hidden), (hidden, outputs)),
            "c": np.zeros(outputs),
        }
        self.params["b"][:hidden] = 1.0  # forget gate

    def forward(self, X):
        p, H = self.params, self.hidden
        h = c = np.zeros((len(X), H))
        cache = []
        for t in range(X.shape[1]):
            z = np.concatenate([X[:, t], h], axis=1)
            a = z @ p["W"] + p["b"]
            f, i, o = (sigmoid(a[:, k * H:(k + 1) * H]) for k in range(3))
            g = np.tanh(a[:, 3 * H:])
            previous = c
            c = f * previous + i * g
            tanh_c = np.tanh(c)
            h = o * tanh_c
            cache.append((z, f, i, o, g, previous, tanh_c))
        return h @ p["V"] + p["c"], (cache, h)

    def loss_and_grads(self, X, Y):
        p, H = self.params, self.hidden
        output, (cache, h) = self.forward(X)
        error = output - Y
        loss = float(np.mean(error ** 2))
        dy = 2 * error / error.size
        grads = {k: np.zeros_like(v) for k, v in p.items()}
        grads["V"] = h.T @ dy
        grads["c"] = dy.sum(0)
        dh = dy @ p["V"].T
        dc = np.zeros_like(dh)
        for z, f, i, o, g, previous, tanh_c in reversed(cache):
            dc = dc + dh * o * (1 - tanh_c ** 2)
            da = np.concatenate([
                dc * previous * f * (1 - f),
                dc * g * i * (1 - i),
                dh * tanh_c * o * (1 - o),
                dc * i * (1 - g ** 2)], axis=1)
            grads["W"] += z.T @ da
            grads["b"] += da.sum(0)
            dh = (da @ p["W"].T)[:, -H:]
            dc = dc * f
        return loss, grads

    def fit(self, X, Y, X_val, Y_val, epochs=60, batch=64, lr=0.01, patience=8, should_stop=None):
        rng = np.random.default_rng(0)
        m = {k: np.zeros_like(v) for k, v in self.params.items()}
        v = {k: np.zeros_like(x) for k, x in self.params.items()}
        best, best_params, waited, step = np.inf, None, 0, 0
        for _ in range(epochs):
            order = rng.permutation(len(X))
            for start in range(0, len(X), batch):
                if should_stop and should_stop():
                    raise RuntimeError("Đã hủy huấn luyện")
                index = order[start:start + batch]
                _, grads = self.loss_and_grads(X[index], Y[index])
                norm = np.sqrt(sum(np.sum(g ** 2) for g in grads.values()))
                clip = min(1.0, 1.0 / (norm + 1e-8))
                step += 1
                for key, grad in grads.items():
                    grad = grad * clip
                    m[key] = 0.9 * m[key] + 0.1 * grad
                    v[key] = 0.999 * v[key] + 0.001 * grad ** 2
                    self.params[key] -= lr * (m[key] / (1 - 0.9 ** step)) / (
                        np.sqrt(v[key] / (1 - 0.999 ** step)) + 1e-8)
            val_loss = float(np.mean((self.forward(X_val)[0] - Y_val) ** 2))
            if val_loss < best - 1e-5:
                best, waited = val_loss, 0
                best_params = {k: x.copy() for k, x in self.params.items()}
            else:
                waited += 1
                if waited >= patience:
                    break
        if best_params is None:
            raise RuntimeError("Huấn luyện không hội tụ")
        self.params = best_params
