Underlying protocol (Connections)
=================================

.. _Connection:

Basics
------

Since UDS is an application layer protocol, it must be used over a data transport protocol. The current industry mostly uses ISO-TP protocol (ISO-15765) over CAN bus (ISO-11898).

Controller Area Network (CAN) protocol is a link layer protocol that sends data over small chunks of 8 bytes. ISO-TP is a transport protocol that allow the transmission of larger frames, usually 4095 bytes maximum although the 2016 version of the standard uses sizes defined over 32bits, which would theoretically allow frames of 4GB.

ISO-TP has been designed to be used for UDS. The current ISO-15765 protocol comes in 4 parts. ISO-15765-2 tells how to transmit large frames and ISO-15765-3 defines how to map the ISO-TP fields to a UDS message.

This project does not implement any communication protocol below the UDS layer, but provides a standard interface to interact with them.

---------

How to
------

Access to the underlying protocol is done through a ``Connection`` object. A user can define his own Connection object by inheriting the ``BaseConnection`` object and implementing the abstract method.

The main interfaces to use with the Connection object are:

.. automethod:: udsoncan.connections.BaseConnection.send
.. automethod:: udsoncan.connections.BaseConnection.wait_frame

---------

Available Connections
---------------------

Some connections are already avaialble and can be imported from the ``udsoncan.connections`` modules. Each of these connections are meant to address a specific use case.

PythonIsoTpConnection
#####################

.. autoclass:: udsoncan.connections.PythonIsoTpConnection
    :members: transport_error

Forwarding transport errors
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

By default, the ISO-TP error handler is independent of the UDS client.
To automatically forward flow-control and consecutive-frame timeout errors,
enable the following option when constructing the connection:

.. code-block:: python

    conn = PythonIsoTpConnection(stack, propagate_transport_errors=True)

The connection preserves the existing ISO-TP error handler and restores it
when closed. Errors reported outside an open connection are ignored, and
attempting to open an already open connection raises ``RuntimeError``
without changing the installed handler. Other ISO-TP errors are not
automatically forwarded since not all of them abort a transmission or
reception.

Alternatively, applications can explicitly forward errors that should abort
a request using ``PythonIsoTpConnection.transport_error()``. Both methods work
with v1.x and v2.x of ``can-isotp``. Do not manually forward the same timeout
errors when automatic propagation is enabled.

For example, when constructing the ISO-TP stack in
:ref:`example_using_python_can`, pass the following function as its
``error_handler`` argument (and define ``conn`` before opening the connection):

.. code-block:: python

    def error_handler(error):
        # Only forward errors that should abort the current request.
        if isinstance(error, (isotp.FlowControlTimeoutError,
                              isotp.ConsecutiveFrameTimeoutError)):
            conn.transport_error(error)

The callback can run in a different thread. Forwarded errors are queued and
raised by the waiting receiver when ``exception=True`` (as used by the UDS
client). Pending errors are discarded when the receive queue is cleared.
Errors reported by a synchronous blocking send may still be raised directly
by the transport layer. Errors not forwarded by the application retain the
existing error reporting behavior.

Request recovery
~~~~~~~~~~~~~~~~

When a UDS client abandons a request, the ISO-TP stack may still be transmitting
or receiving. Before the next UDS request, the connection stops and resets
the previous transport activity and reopens the transport. This applies to
both automatic and manual error forwarding, including ordinary UDS timeouts.
Recovery is deferred to the next request so raising the first error is not
delayed by stopping and restarting the transport threads. This does not
cancel a remote ECU operation or distinguish late responses sent by the ECU.
The connection is intended for sequential UDS requests whose transmissions
have completed. In particular, if using a suppressed positive response without
waiting for a negative response, the caller must ensure that the earlier
transmission has finished before sending another request. A deferred transport
error from the earlier transmission cannot reliably be associated with its
original request. In v2, if an error is queued while waiting for a payload,
the pending error takes precedence over that payload.

SyncAioIsotpConnection
######################

.. autoclass:: udsoncan.connections.SyncAioIsotpConnection

.. warning:: This connection is based on `aioisotp <https://github.com/christiansandberg/aioisotp>`_ which is no longer actively maintained by its author.
    The protocol uses streams rather than datagrams and it still has some `issues <https://github.com/christiansandberg/aioisotp/issues>`_. However, it has
    good performance on Windows.

SocketConnection
################

.. autoclass:: udsoncan.connections.SocketConnection

IsoTPSocketConnection
#####################

.. autoclass:: udsoncan.connections.IsoTPSocketConnection

QueueConnection
################

.. autoclass:: udsoncan.connections.QueueConnection

J2534Connection
################

.. autoclass:: udsoncan.connections.J2534Connection

---------

.. _DefiningNewConnection:

Defining a new Connection
-------------------------

If all of the above Connection does not suits your needs, you can always implement your own Connection.

In order to define a new connection, 6 methods must be implemented as they will be called by the ``Client`` object.

 .. automethod:: udsoncan.connections.BaseConnection.open
 .. automethod:: udsoncan.connections.BaseConnection.close
 .. automethod:: udsoncan.connections.BaseConnection.specific_send
 .. automethod:: udsoncan.connections.BaseConnection.specific_wait_frame
 .. automethod:: udsoncan.connections.BaseConnection.empty_rxqueue
 .. automethod:: udsoncan.connections.BaseConnection.is_open
