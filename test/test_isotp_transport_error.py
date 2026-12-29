"""Hardware-independent tests for explicitly forwarded ISO-TP errors."""

import queue
import threading
import time
import unittest
from unittest.mock import patch

from udsoncan import Request
from udsoncan.client import Client
from udsoncan.configs import default_client_config
from udsoncan.connections import PythonIsoTpConnection
from udsoncan.exceptions import TimeoutException
from udsoncan.services import ReadDataByIdentifier

try:
    import isotp
except ImportError:
    isotp = None


@unittest.skipIf(isotp is None, "can-isotp not installed")
class TestIsoTpTransportError(unittest.TestCase):
    def versions(self):
        return (1, 2) if hasattr(isotp, "TransportLayerLogic") else (1,)

    def make_connection(self, version, forward=True, respond=False, incomplete=False,
                        multiframe=False, automatic=False):
        incoming = queue.Queue()
        errors = queue.Queue()

        def rxfn(timeout=0):
            try:
                return incoming.get(timeout=timeout)
            except queue.Empty:
                return None

        def txfn(msg):
            if msg.data[0] >> 4 == 0:
                if incomplete or multiframe:
                    # First Frame of a 20-byte response, no Consecutive Frames.
                    incoming.put(isotp.CanMessage(arbitration_id=0x708,
                                                  data=bytes.fromhex("10 14 62 f1 90 54 45 53"),
                                                  dlc=8))
                elif respond:
                    incoming.put(isotp.CanMessage(arbitration_id=0x708,
                                                  data=bytes.fromhex("04 62 f1 90 41"),
                                                  dlc=5))
            elif multiframe and msg.data[0] >> 4 == 3:
                # Finish the 20-byte response with two Consecutive Frames.
                incoming.put(isotp.CanMessage(arbitration_id=0x708,
                                              data=bytes.fromhex("21 54 31 32 33 34 35 36"), dlc=8))
                incoming.put(isotp.CanMessage(arbitration_id=0x708,
                                              data=bytes.fromhex("22 37 38 39 30 41 42 43"), dlc=8))
            # No Flow Control is sent in response to a First Frame.

        def error_handler(error):
            errors.put(error)
            if forward:
                conn.transport_error(error)

        if version == 2:
            layer_cls = isotp.TransportLayer
        else:
            layer_cls = getattr(isotp, "TransportLayerLogic", isotp.TransportLayer)

        layer = layer_cls(rxfn=rxfn, txfn=txfn,
                          address=isotp.Address(isotp.AddressingMode.Normal_11bits,
                                                txid=0x700, rxid=0x708),
                          error_handler=error_handler,
                          params={"rx_flowcontrol_timeout": 100,
                                  "rx_consecutive_frame_timeout": 100})
        conn = PythonIsoTpConnection(layer, propagate_transport_errors=automatic)
        return conn, errors, incoming

    def request(self, conn, data):
        config = default_client_config.copy()
        config.update(p2_timeout=1.5, request_timeout=2)
        with Client(conn, config=config) as client:
            return client.send_request(Request(service=ReadDataByIdentifier, data=data))

    def test_missing_flow_control(self):
        for version in self.versions():
            for automatic in (False, True):
                with self.subTest(version=version, automatic=automatic):
                    conn, errors, _ = self.make_connection(version, forward=not automatic,
                                                           automatic=automatic)
                    with self.assertRaises(isotp.FlowControlTimeoutError) as ctx:
                        self.request(conn, bytes.fromhex("f1 90 f1 87 f1 89 f1 8c"))
                    self.assertIs(ctx.exception, errors.get_nowait())

    def test_missing_consecutive_frame(self):
        for version in self.versions():
            for automatic in (False, True):
                with self.subTest(version=version, automatic=automatic):
                    conn, errors, _ = self.make_connection(version, incomplete=True,
                                                           forward=not automatic, automatic=automatic)
                    with self.assertRaises(isotp.ConsecutiveFrameTimeoutError) as ctx:
                        self.request(conn, bytes.fromhex("f1 90"))
                    self.assertIs(ctx.exception, errors.get_nowait())

    def test_automatic_handler_restored_and_other_errors_not_forwarded(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, errors, incoming = self.make_connection(version, forward=False,
                                                              automatic=True)
                layer = conn.subconn.isotp_layer
                original_handler = layer.error_handler
                with conn.open():
                    # An unexpected Flow Control is reported, but does not abort a request.
                    incoming.put(isotp.CanMessage(arbitration_id=0x708,
                                                  data=bytes.fromhex("30 00 00"), dlc=3))
                    self.assertIsInstance(errors.get(timeout=1), isotp.UnexpectedFlowControlError)
                    with self.assertRaises(TimeoutException):
                        conn.wait_frame(timeout=0.05, exception=True)
                self.assertIs(layer.error_handler, original_handler)

                with conn.open():
                    self.assertIsNot(layer.error_handler, original_handler)
                self.assertIs(layer.error_handler, original_handler)

    def test_automatic_without_user_handler(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, _, _ = self.make_connection(version, forward=False, automatic=True)
                layer = conn.subconn.isotp_layer
                layer.error_handler = None
                with self.assertRaises(isotp.FlowControlTimeoutError):
                    self.request(conn, bytes.fromhex("f1 90 f1 87 f1 89 f1 8c"))
                self.assertIsNone(layer.error_handler)

    def test_repeated_open_preserves_error_handler(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, errors, _ = self.make_connection(version, forward=False,
                                                       automatic=True)
                layer = conn.subconn.isotp_layer
                original_handler = layer.error_handler
                with conn.open():
                    installed_handler = layer.error_handler
                    with self.assertRaises(RuntimeError):
                        conn.open()
                    self.assertTrue(conn.is_open())
                    self.assertIs(layer.error_handler, installed_handler)
                    conn.send(bytes.fromhex("22 f1 90 f1 87 f1 89 f1 8c"))
                    with self.assertRaises(isotp.FlowControlTimeoutError) as ctx:
                        conn.wait_frame(timeout=1, exception=True)
                    self.assertIs(ctx.exception, errors.get_nowait())
                self.assertIs(layer.error_handler, original_handler)

    def test_errors_outside_open_connection_are_ignored(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, _, _ = self.make_connection(version)
                error = RuntimeError("error from inactive connection")
                conn.transport_error(error)
                with conn.open():
                    with self.assertRaises(TimeoutException):
                        conn.wait_frame(timeout=0, exception=True)
                conn.transport_error(error)
                with conn.open():
                    with self.assertRaises(TimeoutException):
                        conn.wait_frame(timeout=0, exception=True)

    def test_normal_response(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, errors, _ = self.make_connection(version, respond=True)
                response = self.request(conn, bytes.fromhex("f1 90"))
                self.assertEqual(response.data, bytes.fromhex("f1 90 41"))
                self.assertTrue(errors.empty())

    def test_multiframe_response(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, errors, _ = self.make_connection(version, multiframe=True)
                response = self.request(conn, bytes.fromhex("f1 90"))
                self.assertEqual(response.data, bytes.fromhex("f1 90") + b"TEST1234567890ABC")
                self.assertTrue(errors.empty())

    def test_request_after_failure(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, errors, _ = self.make_connection(version, respond=True)
                config = default_client_config.copy()
                config.update(p2_timeout=1.5, request_timeout=2)
                with Client(conn, config=config) as client:
                    with self.assertRaises(isotp.FlowControlTimeoutError):
                        client.send_request(Request(service=ReadDataByIdentifier,
                                                    data=bytes.fromhex("f1 90 f1 87 f1 89 f1 8c")))
                    response = client.send_request(Request(service=ReadDataByIdentifier,
                                                           data=bytes.fromhex("f1 90")))
                    self.assertEqual(response.data, bytes.fromhex("f1 90 41"))

    def test_request_after_application_timeout(self):
        # The UDS P2 deadline can expire while the ISO-TP transfer is still
        # active. The old transfer must not poison the subsequent request.
        for version in self.versions():
            for automatic in (False, True):
                for direction in ("tx", "rx"):
                    with self.subTest(version=version, automatic=automatic, direction=direction):
                        conn, errors, incoming = self.make_connection(
                            version, forward=not automatic, automatic=automatic)
                        layer = conn.subconn.isotp_layer
                        layer.params.rx_flowcontrol_timeout = 500
                        layer.params.rx_consecutive_frame_timeout = 500
                        transfer_started = threading.Event()

                        def txfn(msg):
                            frame_type = msg.data[0] >> 4
                            if frame_type == 1:  # Request A's First Frame
                                transfer_started.set()
                                # No Flow Control response.
                            elif frame_type == 0:
                                if bytes(msg.data[2:4]) == bytes.fromhex("f1 90"):
                                    # Request A: incomplete ECU response.
                                    incoming.put(isotp.CanMessage(
                                        arbitration_id=0x708,
                                        data=bytes.fromhex("10 14 62 f1 90 54 45 53"),
                                        dlc=8))
                                else:
                                    # Request B: valid response, delayed to allow
                                    # a stale error to reach the waiting client.
                                    timer = threading.Timer(
                                        0.6 if direction == "rx" else 0.05,
                                        incoming.put,
                                        args=(isotp.CanMessage(
                                            arbitration_id=0x708,
                                            data=bytes.fromhex("04 62 f1 87 41"),
                                            dlc=5),))
                                    timer.daemon = True
                                    self.addCleanup(timer.cancel)
                                    timer.start()
                            elif frame_type == 3:  # FC for A's incomplete response
                                transfer_started.set()

                        layer.txfn = txfn
                        config = default_client_config.copy()
                        config.update(p2_timeout=0.15, request_timeout=2)
                        first_data = ("f1 90 f1 87 f1 89 f1 8c" if direction == "tx"
                                      else "f1 90")
                        with Client(conn, config=config) as client:
                            with self.assertRaises(TimeoutException):
                                client.send_request(Request(
                                    service=ReadDataByIdentifier,
                                    data=bytes.fromhex(first_data)))
                            self.assertTrue(transfer_started.is_set(),
                                            "Request A did not start its ISO-TP transfer")
                            client.set_config("p2_timeout", 1.5)
                            response = client.send_request(Request(
                                service=ReadDataByIdentifier,
                                data=bytes.fromhex("f1 87")))
                            self.assertEqual(response.data, bytes.fromhex("f1 87 41"))

    def test_error_not_forwarded(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, errors, _ = self.make_connection(version, forward=False)
                with conn.open():
                    conn.send(bytes.fromhex("22 f1 90 f1 87 f1 89 f1 8c"))
                    with self.assertRaises(TimeoutException):
                        conn.wait_frame(timeout=0.5, exception=True)
                    self.assertIsInstance(errors.get_nowait(), isotp.FlowControlTimeoutError)

    def test_pending_error_and_empty_queue(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, _, _ = self.make_connection(version)
                with conn.open():
                    error = RuntimeError("transport failure")
                    conn.transport_error(error)
                    with self.assertRaises(RuntimeError) as ctx:
                        conn.wait_frame(timeout=0, exception=True)
                    self.assertIs(ctx.exception, error)
                    with self.assertRaises(TimeoutException):
                        conn.wait_frame(timeout=0, exception=True)
                    conn.transport_error(error)
                    self.assertIsNone(conn.wait_frame(timeout=0, exception=False))
                    conn.transport_error(error)
                    conn.empty_rxqueue()
                    with self.assertRaises(TimeoutException):
                        conn.wait_frame(timeout=0, exception=True)
                    conn.transport_error(error)

                with conn.open():
                    # No stale error from the previous connection.
                    with self.assertRaises(TimeoutException):
                        conn.wait_frame(timeout=0, exception=True)

    def test_error_interrupts_indefinite_receive(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, _, _ = self.make_connection(version)
                result = queue.Queue()
                waiting = threading.Event()

                def receive():
                    waiting.set()
                    try:
                        result.put(conn.wait_frame(timeout=None, exception=True))
                    except Exception as error:
                        result.put(error)

                with conn.open():
                    waiter = threading.Thread(target=receive, daemon=True)
                    waiter.start()
                    self.assertTrue(waiting.wait(timeout=1))
                    waiter.join(timeout=0.05)
                    self.assertTrue(waiter.is_alive())
                    error = RuntimeError("transport failure")
                    conn.transport_error(error)
                    self.assertIs(result.get(timeout=1), error)
                    waiter.join(timeout=1)
                    self.assertFalse(waiter.is_alive())

    def test_v2_error_reported_during_receive_takes_precedence(self):
        if 2 not in self.versions():
            self.skipTest("can-isotp v2 transport not installed")

        conn, _, _ = self.make_connection(2)
        error = isotp.FlowControlTimeoutError("transfer failed")

        def receive_with_error(*args, **kwargs):
            # An error is forwarded before recv() returns a frame. The
            # pending error must abort the exchange, not be silently lost.
            conn.transport_error(error)
            return bytearray(b"abc")

        with conn.open():
            with patch.object(conn.subconn.isotp_layer, "recv",
                              side_effect=receive_with_error):
                with self.assertRaises(isotp.FlowControlTimeoutError) as ctx:
                    conn.wait_frame(timeout=1, exception=True)
                self.assertIs(ctx.exception, error)

    def test_finite_receive_timeout(self):
        for version in self.versions():
            with self.subTest(version=version):
                conn, _, _ = self.make_connection(version)
                with conn.open():
                    start = time.monotonic()
                    with self.assertRaises(TimeoutException):
                        conn.wait_frame(timeout=0.05, exception=True)
                    self.assertGreaterEqual(time.monotonic() - start, 0.04)
