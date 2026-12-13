from anomalyguard.coleta.connectors.collector import Collector
from anomalyguard.coleta.connectors.opensearch import OpenSearchConnector
from anomalyguard.coleta.connectors.prometheus import PrometheusConnector
from anomalyguard.coleta.connectors.service_map import ServiceMap


def build_collector(prometheus_url, opensearch_url):
    service_map = ServiceMap.demo()
    return Collector([PrometheusConnector(prometheus_url, service_map), OpenSearchConnector(opensearch_url, service_map)])
