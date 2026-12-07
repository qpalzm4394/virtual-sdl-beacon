"""NumPy float64 reference for exact GP posteriors and k-NN novelty, independent of GPyTorch."""

import numpy as np


def kernel_matrix(kind: str, left: np.ndarray, right: np.ndarray, lengthscale, outputscale: float) -> np.ndarray:
    scaled = (left[:, None, :] - right[None, :, :]) / np.asarray(lengthscale, dtype=float)
    squared = np.sum(scaled**2, axis=-1)
    if kind == "rbf":
        return outputscale * np.exp(-0.5 * squared)
    if kind == "matern52":
        distance = np.sqrt(squared)
        return outputscale * (1.0 + np.sqrt(5.0) * distance + 5.0 * squared / 3.0) * np.exp(-np.sqrt(5.0) * distance)
    raise ValueError(kind)


def posterior(
    kind: str, train_x: np.ndarray, train_y: np.ndarray, test_x: np.ndarray, hyperparameters: dict
) -> tuple[np.ndarray, np.ndarray]:
    """Latent posterior mean and covariance of one output in original outcome units."""
    center, spread = train_y.mean(), train_y.std(ddof=1)
    standardized = (train_y - center) / spread
    lengthscale, outputscale = hyperparameters["lengthscale"], hyperparameters["outputscale"]
    noise = hyperparameters["noise_variance_standardized"]
    constant = hyperparameters["constant_mean_standardized"]
    gram = kernel_matrix(kind, train_x, train_x, lengthscale, outputscale) + noise * np.eye(len(train_x))
    cross = kernel_matrix(kind, train_x, test_x, lengthscale, outputscale)
    prior = kernel_matrix(kind, test_x, test_x, lengthscale, outputscale)
    mean = constant + cross.T @ np.linalg.solve(gram, standardized - constant)
    covariance = prior - cross.T @ np.linalg.solve(gram, cross)
    return center + spread * mean, spread**2 * covariance


def knn_sum(samples: np.ndarray, archive: np.ndarray, neighbours: int) -> np.ndarray:
    distances = np.sqrt(np.sum((samples[:, None, :] - archive[None, :, :]) ** 2, axis=-1))
    return np.sort(distances, axis=1)[:, : min(neighbours, len(archive))].sum(axis=1)
