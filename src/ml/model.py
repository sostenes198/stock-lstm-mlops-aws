from __future__ import annotations

from typing import Any

from ml.hyperparameters import HyperParameters


def build_lstm_model(hp: HyperParameters) -> Any:
    """Build and compile a stacked LSTM model using the Keras functional API."""
    import tensorflow as tf

    inputs = tf.keras.Input(shape=(hp.lookback, 1))
    x = inputs
    for i in range(hp.layers):
        x = tf.keras.layers.LSTM(hp.units, return_sequences=(i < hp.layers - 1))(x)
        x = tf.keras.layers.Dropout(hp.dropout)(x)
    outputs = tf.keras.layers.Dense(hp.horizon)(x)

    model = tf.keras.Model(inputs=inputs, outputs=outputs)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=hp.learning_rate),
        loss="mse",
        metrics=["mae"],
    )
    return model
