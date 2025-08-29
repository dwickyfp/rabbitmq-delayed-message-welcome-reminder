# Dockerfile
FROM rabbitmq:3.13-management

# Install curl (dan CA cert) agar bisa download plugin
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends curl ca-certificates; \
    rm -rf /var/lib/apt/lists/*

# Sesuaikan versi plugin dengan versi RabbitMQ mayor/minor yang kamu pakai
ARG RMQ_PLUGIN_VER=3.13.0
ENV PLUGIN_URL=https://github.com/rabbitmq/rabbitmq-delayed-message-exchange/releases/download/v${RMQ_PLUGIN_VER}/rabbitmq_delayed_message_exchange-${RMQ_PLUGIN_VER}.ez

# Download plugin ke folder plugins resmi
RUN curl -fsSL "$PLUGIN_URL" -o "$RABBITMQ_HOME/plugins/rabbitmq_delayed_message_exchange-${RMQ_PLUGIN_VER}.ez"

# Enable plugin (management sudah aktif di image -management)
RUN rabbitmq-plugins enable --offline rabbitmq_delayed_message_exchange