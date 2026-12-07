# Copyright 2016 – present Doug Latornell, 43ravens

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

#    http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests for nemo_nowcast.log_aggregator module."""

import io
import logging
import logging.config
import signal
import sys
from unittest.mock import call, Mock, patch

import pytest
import yaml
import zmq

from nemo_nowcast import log_aggregator


@patch("nemo_nowcast.log_aggregator.CommandLineInterface")
@patch("nemo_nowcast.log_aggregator.Config")
@patch("nemo_nowcast.log_aggregator._configure_logging")
@patch("nemo_nowcast.log_aggregator.logging")
@patch("nemo_nowcast.log_aggregator.run")
class TestMain:
    """Unit tests for log_aggregator.main function."""

    def test_commandline_interface(
        self, m_run, m_logging, m_config_logging, m_config, m_cli
    ):
        log_aggregator.main()
        args, kwargs = m_cli.call_args_list[0]
        assert args[0] == "log_aggregator"
        assert "package" in kwargs
        assert "description" in kwargs
        m_cli.build_parser.asser_called_once_with()

    def test_cli_parser(self, m_run, m_logging, m_config_logging, m_config, m_cli):
        log_aggregator.main()
        m_cli().parser.parse_args.assert_called_once_with()

    def test_config_load(self, m_run, m_logging, m_config_logging, m_config, m_cli):
        m_cli().parser.parse_args.return_value = Mock(config_file="nowcast.yaml")
        log_aggregator.main()
        m_config().load.assert_called_once_with("nowcast.yaml")

    def test_logging_config(self, m_run, m_logging, m_config_logging, m_config, m_cli):
        log_aggregator.main()
        m_config_logging.assert_called_once_with(m_config())

    @patch("nemo_nowcast.log_aggregator.logger")
    def test_logging_info(
        self, m_logger, m_run, m_logging, m_config_logging, m_config, m_cli
    ):
        log_aggregator.main()
        assert m_logger.info.call_count == 2

    def test_run(self, m_run, m_logging, m_config_logging, m_config, m_cli):
        log_aggregator.main()
        m_run.assert_called_once_with(m_config())


@patch("nemo_nowcast.log_aggregator.logging.config")
class TestConfigureLogging:
    """Unit tests for log_aggregator._configure_logging function."""

    config = {
        "logging": {
            "aggregator": {
                "handlers": {
                    "info_text": {
                        "class": "logging.handlers.RotatingFileHandler",
                        "backupCount": 7,
                    }
                }
            }
        }
    }

    def test_change_rotating_logger_handler_to_watched(self, m_logging_config):
        log_aggregator._configure_logging(self.config)
        handler = self.config["logging"]["aggregator"]["handlers"]["info_text"]
        assert handler["class"] == "logging.handlers.WatchedFileHandler"
        assert "backupCount" not in handler

    def test_logging_configure_dictConfig(self, m_logging_config):
        log_aggregator._configure_logging(self.config)
        m_logging_config.dictConfig.assert_called_once_with(
            self.config["logging"]["aggregator"]
        )


@patch("nemo_nowcast.log_aggregator.context")
@patch("nemo_nowcast.log_aggregator._install_signal_handlers")
@patch("nemo_nowcast.log_aggregator._process_messages")
class TestRun:
    """Unit tests for log_aggregator.run function."""

    def test_manager_port(self, m_proc_msgs, m_ish, m_context):
        config = {"zmq": {"host": "localhost", "ports": {"logging": {"manager": 4343}}}}
        log_aggregator.run(config)
        m_context.socket(zmq.SUB).connect.assert_called_once_with(
            "tcp://localhost:4343"
        )

    def test_local_worker_ports_list(self, m_proc_msgs, m_ish, m_context):
        config = {
            "zmq": {
                "host": "localhost",
                "ports": {"logging": {"workers": [4345, 4346]}},
            }
        }
        log_aggregator.run(config)
        assert m_context.socket(zmq.SUB).connect.call_args_list == [
            call("tcp://localhost:4345"),
            call("tcp://localhost:4346"),
        ]

    def test_remote_worker(self, m_proc_msgs, m_ish, m_context):
        config = {
            "zmq": {
                "host": "localhost",
                "ports": {"logging": {"manager": "salish:4348"}},
            }
        }
        log_aggregator.run(config)
        m_context.socket(zmq.SUB).connect.assert_called_once_with("tcp://salish:4348")

    def test_install_signal_handlers(self, m_proc_msgs, m_ish, m_context):
        config = {"zmq": {"host": "localhost", "ports": {"logging": {"worker": 4343}}}}
        log_aggregator.run(config)
        m_ish.assert_called_once_with(m_context.socket())

    def test_process_messages(self, m_proc_msgs, m_ish, m_context):
        config = {"zmq": {"host": "localhost", "ports": {"logging": {"worker": 4343}}}}
        log_aggregator.run(config)
        m_proc_msgs.assert_called_once_with(m_context.socket())


@patch("nemo_nowcast.log_aggregator.zmq.Socket", spec=zmq.Socket)
@patch("nemo_nowcast.log_aggregator.logger")
class TestLogMessages:
    """Unit test for log_aggregator._log_messages function."""

    def test_log_messages(self, m_logger, m_socket):
        m_socket.recv_multipart.return_value = [b"worker_name.INFO", b"message"]
        log_aggregator._log_messages(m_socket)
        m_logger.log.assert_called_once_with(
            logging.INFO, "message", extra={"logger_name": "worker_name"}
        )


@pytest.mark.parametrize(
    "i, sig", [(0, signal.SIGHUP), (1, signal.SIGINT), (2, signal.SIGTERM)]
)
class TestInstallSignalHandlers:
    """Unit tests for log_aggregator._install_signal_handlers function."""

    def test_signal_handlers(self, i, sig):
        with patch("nemo_nowcast.log_aggregator.signal.signal") as m_signal:
            log_aggregator._install_signal_handlers(Mock(name="socket"))
        args, kwargs = m_signal.call_args_list[i]
        assert args[0] == sig


class TestURLMaskingFormatter:
    """Unit tests for log_aggregator.URLMaskingFormatter class."""

    @staticmethod
    def _make_record(msg, *args, exc_info=None, extra=None):
        record = logging.LogRecord(
            name="test_logger",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg=msg,
            args=args,
            exc_info=exc_info,
        )
        if extra:
            for key, value in extra.items():
                setattr(record, key, value)
        return record

    @pytest.mark.parametrize("param", ["token", "api_key", "password", "secret"])
    def test_default_sensitive_params_first_query_param(self, param):
        formatter = log_aggregator.URLMaskingFormatter("%(message)s")
        record = self._make_record(
            f"fetching https://example.com/api?{param}=supersecret&format=json"
        )
        assert (
            formatter.format(record)
            == f"fetching https://example.com/api?{param}=********&format=json"
        )

    @pytest.mark.parametrize("param", ["token", "api_key", "password", "secret"])
    def test_default_sensitive_params_subsequent_query_param(self, param):
        formatter = log_aggregator.URLMaskingFormatter("%(message)s")
        record = self._make_record(
            f"fetching https://example.com/api?method=get&{param}=supersecret&limit=10"
        )
        assert (
            formatter.format(record)
            == f"fetching https://example.com/api?method=get&{param}=********&limit=10"
        )

    def test_custom_sensitive_params_override_defaults(self):
        formatter = log_aggregator.URLMaskingFormatter(
            "%(message)s", sensitive_params=["auth", "session_id"]
        )
        record = self._make_record(
            "https://example.com/api?token=keepme&auth=hide1&session_id=hide2"
        )
        assert (
            formatter.format(record)
            == "https://example.com/api?token=keepme&auth=********&session_id=********"
        )

    def test_empty_sensitive_params_disables_masking(self):
        formatter = log_aggregator.URLMaskingFormatter(
            "%(message)s", sensitive_params=[]
        )
        msg = "https://example.com/api?token=visible&api_key=also_visible"
        record = self._make_record(msg)
        assert formatter.format(record) == msg

    def test_case_insensitive_matching_preserves_param_casing(self):
        formatter = log_aggregator.URLMaskingFormatter(
            "%(message)s", sensitive_params=["API_Key", "token"]
        )
        record = self._make_record(
            "https://example.com/api?Token=abc123&api_key=xyz789&Api_Key=mixed"
        )
        assert (
            formatter.format(record)
            == "https://example.com/api?Token=********&api_key=********&Api_Key=********"
        )

    def test_multiple_urls_in_single_message(self):
        formatter = log_aggregator.URLMaskingFormatter("%(message)s")
        record = self._make_record(
            "redirected from https://a.example.com?token=one to https://b.example.com?x=1&secret=two"
        )
        assert (
            formatter.format(record)
            == "redirected from https://a.example.com?token=******** to https://b.example.com?x=1&secret=********"
        )

    def test_non_sensitive_params_and_userinfo_unchanged(self):
        formatter = log_aggregator.URLMaskingFormatter("%(message)s")
        msg = "https://user:pass@example.com/data?station=46001&year=2026"
        record = self._make_record(msg)
        assert formatter.format(record) == msg

    @pytest.mark.parametrize(
        "msg, expected",
        [
            (
                'GET "https://example.com/api?token=abc123"',
                'GET "https://example.com/api?token=********"',
            ),
            (
                "fetching 'https://example.com/api?token=abc123'",
                "fetching 'https://example.com/api?token=********'",
            ),
            (
                "(https://example.com/api?token=abc123)",
                "(https://example.com/api?token=********)",
            ),
            (
                "[https://example.com/api?token=abc123]",
                "[https://example.com/api?token=********]",
            ),
            (
                "<https://example.com/api?token=abc123>",
                "<https://example.com/api?token=********>",
            ),
            (
                "https://example.com/api?token=abc123#section1",
                "https://example.com/api?token=********#section1",
            ),
        ],
    )
    def test_preserves_surrounding_delimiters_and_fragments(self, msg, expected):
        formatter = log_aggregator.URLMaskingFormatter("%(message)s")
        record = self._make_record(msg)
        assert formatter.format(record) == expected

    def test_custom_mask_string(self):
        formatter = log_aggregator.URLMaskingFormatter("%(message)s", mask="REDACTED")
        record = self._make_record("https://example.com/api?token=abc123")
        assert formatter.format(record) == "https://example.com/api?token=REDACTED"

    def test_format_kwarg_alias(self):
        formatter = log_aggregator.URLMaskingFormatter(
            format="%(levelname)s [%(logger_name)s] %(message)s"
        )
        record = self._make_record(
            "https://example.com/api?token=abc123", extra={"logger_name": "worker"}
        )
        assert (
            formatter.format(record)
            == "INFO [worker] https://example.com/api?token=********"
        )

    def test_masks_urls_in_exception_traceback(self):
        formatter = log_aggregator.URLMaskingFormatter("%(message)s")
        try:
            raise RuntimeError(
                "401 Unauthorized for url: https://example.com/api?token=topsecret"
            )
        except RuntimeError:
            exc_info = sys.exc_info()
        record = self._make_record("request failed", exc_info=exc_info)
        formatted = formatter.format(record)
        assert "topsecret" not in formatted
        assert "https://example.com/api?token=********" in formatted

    def test_yaml_dictConfig_integration(self):
        yaml_config = """
        version: 1
        disable_existing_loggers: False
        formatters:
          masked:
            '()': nemo_nowcast.log_aggregator.URLMaskingFormatter
            format: '%(levelname)s [%(logger_name)s] %(message)s'
            sensitive_params:
              - token
              - custom_key
            mask: '***'
        handlers:
          memory:
            class: logging.StreamHandler
            level: DEBUG
            formatter: masked
        loggers:
          test_url_masking_integration:
            level: DEBUG
            propagate: False
            handlers:
              - memory
        """
        config = yaml.safe_load(yaml_config)
        stream = io.StringIO()
        config["handlers"]["memory"]["stream"] = stream
        logging.config.dictConfig(config)
        test_logger = logging.getLogger("test_url_masking_integration")
        try:
            test_logger.info(
                "downloading https://example.com/data?token=secret1&custom_key=secret2&id=42",
                extra={"logger_name": "download_worker"},
            )
        finally:
            test_logger.handlers.clear()
        assert (
            stream.getvalue().strip()
            == "INFO [download_worker] downloading https://example.com/data?token=***&custom_key=***&id=42"
        )

    def test_configure_logging_with_url_masking_formatter(self, tmp_path):
        log_file = tmp_path / "nowcast.log"
        config = {
            "logging": {
                "aggregator": {
                    "version": 1,
                    "disable_existing_loggers": False,
                    "formatters": {
                        "simple": {
                            "()": "nemo_nowcast.log_aggregator.URLMaskingFormatter",
                            "format": "%(levelname)s [%(logger_name)s] %(message)s",
                            "sensitive_params": ["token"],
                        }
                    },
                    "handlers": {
                        "info_text": {
                            "class": "logging.handlers.RotatingFileHandler",
                            "level": "INFO",
                            "formatter": "simple",
                            "filename": str(log_file),
                            "backupCount": 7,
                        }
                    },
                    "root": {
                        "level": "INFO",
                        "handlers": ["info_text"],
                    },
                }
            }
        }
        root_logger = logging.getLogger()
        orig_handlers = list(root_logger.handlers)
        orig_level = root_logger.level
        try:
            log_aggregator._configure_logging(config)
            log_aggregator.logger.info(
                "fetching https://example.com/api?token=mysecret&page=1",
                extra={"logger_name": "worker"},
            )
            for handler in root_logger.handlers:
                handler.flush()
                handler.close()
        finally:
            root_logger.handlers = orig_handlers
            root_logger.setLevel(orig_level)
        assert (
            log_file.read_text().strip()
            == "INFO [worker] fetching https://example.com/api?token=********&page=1"
        )
