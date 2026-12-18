#
# auto-pts - The Bluetooth PTS Automation Framework
#
# Copyright (c) 2017, Intel Corporation.
#
# This program is free software; you can redistribute it and/or modify it
# under the terms and conditions of the GNU General Public License,
# version 2, as published by the Free Software Foundation.
#
# This program is distributed in the hope it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE.  See the GNU General Public License for
# more details.
#

import logging
import re
import time

from autopts.ptsprojects.common_wid import Service, get_backend, get_wid_handler
from autopts.ptsprojects.stack import get_stack
from autopts.pybtp import btp
from autopts.pybtp.types import MeshVals, Perm, WIDParams

# Mesh ATS ver. 1.0
log = logging.debug


def mesh_wid_hdl(wid, description, test_case_name):
    """Dynamically resolves and invokes the Mesh WID handler for the active backend."""
    handler = get_wid_handler(get_backend(), Service.MESH)
    return handler(wid, description, test_case_name)


def mesh_wid_hdl_rpr_2ptses(wid, description, test_case_name):
    if wid == 33:
        log("%s, %r, %r, %s", mesh_wid_hdl_rpr_2ptses.__name__, wid, description,
            test_case_name)
        return True
    return mesh_wid_hdl(wid, description, test_case_name)


def mesh_wid_hdl_rpr_persistent_storage(wid, description, test_case_name):
    if wid == 13:
        log("%s, %r, %r, %s", mesh_wid_hdl_rpr_persistent_storage.__name__,
            wid, description, test_case_name)
        return hdl_wid_13_persistent_storage(WIDParams(wid, description,
                                                       test_case_name))
    return mesh_wid_hdl(wid, description, test_case_name)


def mesh_wid_hdl_rpr_persistent_storage_alt(wid, description, test_case_name):
    if wid == 13:
        log("%s, %r, %r, %s", mesh_wid_hdl_rpr_persistent_storage_alt.__name__,
            wid, description, test_case_name)
        return hdl_wid_13_persistent_storage(WIDParams(wid, description,
                                                       test_case_name))

    return mesh_wid_hdl(wid, description, test_case_name)


def find_src_dst(description):
    pattern = re.compile(r'(SRC|DST):\s+\[([0][xX][0-9a-fA-F]+)]')
    params = pattern.findall(description)
    if not params:
        logging.error("%s parsing error", hdl_wid_35.__name__)
        return False

    params = dict(params)

    src = int(params.get('SRC'), 16)
    dst = int(params.get('DST'), 16)
    return src, dst


# wid handlers section begin
def hdl_wid_6(params: WIDParams):
    """
    Implements: SEND_ADV_BEACON
    description: Advertising Mesh Beacon Packet. Wait for other side to be
                 ready and click OK to broadcast Mesh beacon packet, otherwise
                 click Cancel.
    """
    stack = get_stack()
    attention_duration = 0x00

    if not stack.mesh.is_initialized:
        btp.mesh_config_prov()
        btp.mesh_start()

        if stack.mesh.iut_is_provisioner:
            btp.mesh_prov_node()

    if stack.mesh.iut_is_provisioner:
        if stack.mesh.provisioning_in_progress.data:
            stack.mesh.wait_for_prov_link_close(timeout=90)

        if bool('LT2' in params.test_case_name):
            stack.mesh.address_lt2 = stack.mesh.address_lt1 + 1
            btp.mesh_provision_adv(stack.mesh.dev_uuid_lt2, stack.mesh.address_lt2, attention_duration)
        else:
            btp.mesh_provision_adv(stack.mesh.dev_uuid, stack.mesh.address_lt1, attention_duration)

    return True


def hdl_wid_7(params: WIDParams):
    """
    Implements: ENTER_NUMBER
    description: Please enter the number:
    """
    stack = get_stack()
    pattern = re.compile(
        r'(the\snumber):\s\s+([0-9]+)')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_7.__name__)
        ret = stack.mesh.oob_data.data
    else:
        params = dict(params)
        stack.mesh.oob_data.data = int(params.get('the number'))
        btp.mesh_input_number(stack.mesh.oob_data.data)
        ret = True

    # cleanup
    stack.mesh.oob_data.data = None
    stack.mesh.oob_action.data = None
    return ret


def hdl_wid_8(params: WIDParams):
    """
    Implements: ENTER_STRING
    description: Please enter string:
    """
    stack = get_stack()

    pattern = re.compile(
        r'(string):\s\s+([a-zA-Z]+).')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_7.__name__)
        ret = stack.mesh.oob_data.data.decode('UTF-8')
    else:
        params = dict(params)
        stack.mesh.oob_data.data = params.get('string')
        btp.mesh_input_string(stack.mesh.oob_data.data)
        ret = True

    # cleanup
    stack.mesh.oob_data.data = None
    stack.mesh.oob_action.data = None
    return ret


def hdl_wid_10(_: WIDParams):
    """
    Implements:
    description: Please twist the number of times:
    """
    stack = get_stack()
    ret = stack.mesh.oob_data.data
    # cleanup
    stack.mesh.oob_data.data = None
    stack.mesh.oob_action.data = None
    return ret


def hdl_wid_12(_: WIDParams):
    """
    Implements: RE_PROVISIONING_NODE
    description: There is no shared security information. Please start
                 provisioning from a remote or an additional provisioner side.
                 Remove the remote side's security information if any.
    """
    stack = get_stack()

    if not stack.mesh.is_initialized:
        btp.mesh_config_prov()
        btp.mesh_start()

        if stack.mesh.iut_is_provisioner:
            btp.mesh_prov_node()

    return True


def hdl_wid_13(params: WIDParams):
    """
    Implements: RE_PROVISIONING_PROVISIONER
    description: There is no shared security information. Please remove any
                 security information if any. PTS is waiting for beacon to
                 start provisioning from IUT with UUID value indicated in 'TSPX_device_uuid'
    """
    stack = get_stack()

    if not stack.mesh.is_initialized:
        btp.mesh_config_prov()
        btp.mesh_start()

    if stack.mesh.is_provisioned.data:
        btp.mesh_reset()

    return True


def hdl_wid_13_persistent_storage(params: WIDParams, comp=0):
    """
    Implements: RE_PROVISIONING_PROVISIONER
    description: There is no shared security information. Please remove any
                 security information if any. PTS is waiting for beacon to
                 start provisioning from IUT with UUID value indicated in 'TSPX_device_uuid'
    """

    btp.mesh_config_prov()
    btp.mesh_start()

    return True


def hdl_wid_17(_: WIDParams):
    """
    Implements: RECEIVED_NETWORK_DATA
    description: PTS will send a packet to the IUT. Please click OK when ready
                 to receive a packet.
    """
    btp.mesh_store_net_data()
    return True


def hdl_wid_18(params: WIDParams):
    """
    Implements: CONFIRM_NETWORK_DATA
    description: Please confirm the following network packet was received: %s
    """
    stack = get_stack()

    stack.mesh.net_recv_ev_store.data = False

    if stack.mesh.net_recv_ev_data.data is None:
        logging.error("Network Packet not received!")
        return False

    # This pattern is matching Time to Live (TTL) value, Control (CTL),
    # Source (SRC) Destination (DST) and Payload of the network packet
    # to be received
    pattern = re.compile(r'(TTL|CTL|SRC|DST|TransportPDU):'
                         r'\s+\[([0][xX][0-9a-fA-F]+)]')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_18.__name__)
        return False

    params = dict(params)
    pdu = hex(int(params['TransportPDU'], 16))
    ttl = int(params.get('TTL'), 16)
    ctl = int(params.get('CTL'), 16)
    src = int(params.get('SRC'), 16)
    dst = int(params.get('DST'), 16)

    (recv_ttl, recv_ctl, recv_src, recv_dst, recv_pdu) = \
        stack.mesh.net_recv_ev_data.data
    recv_pdu = hex(int(recv_pdu, 16))

    if pdu == recv_pdu and ttl == recv_ttl and ctl == recv_ctl \
            and src == recv_src and dst == recv_dst:
        return True
    return False


def hdl_wid_19(params: WIDParams):
    """
    Implements: SEND_NETWORK_DATA
    description: Please send a network packet with maximum TransportPDU size
                 with the following network header: %s
    """

    # This pattern is matching Time to Live (TTL) value, Source (SRC) and
    # Destination (DST) of the network packet to be sent
    pattern = re.compile(r'(TTL|SRC|DST):\s+\[([0][xX][0-9a-fA-F]+)]')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_19.__name__)
        return False

    params = dict(params)

    btp.mesh_net_send(params.get('TTL', None), params.get('SRC'),
                      params.get('DST'), '01020304')
    return True


def hdl_wid_20(_: WIDParams):
    """
    Implements: ENTER_GROUP_ADDRESS
    description: Please enter a valid group address the IUT knows
    """
    return 'C000'


def hdl_wid_21(_: WIDParams):
    """
    Implements: ENTER_VIRTUAL_ADDRESS
    description: Please enter a valid virtual address the IUT knows
    """

    # Should generate virtual address 0x8000
    addr = btp.mesh_va_add('f5f4ca5e1d710dc6f9fa1bd4c32ca61e')

    logging.debug("Virtual address = %r", addr)
    return f'{addr:x}'


def hdl_wid_22(params: WIDParams):
    """
    Implements:
    description: Please bind an AppKey to a Model Id = %d for the testing.
    """
    stack = get_stack()

    if not stack.mesh.iut_is_provisioner:
        return True

    pattern = re.compile(
        r'(Model\sId)\s=\s+([0-9a-fA-F]+)')
    command_params = pattern.findall(params.description)
    if not command_params:
        logging.error("%s parsing error", hdl_wid_22.__name__)
        return

    command_params = dict(command_params)

    model_id = int(command_params.get('Model Id'), 16)
    app_key_idx = 0x0000

    if len(stack.mesh.nodes_expected.data) == 2 and bool('LT2' in params.test_case_name):
        btp.mesh_cfg_model_app_bind(stack.mesh.net_idx, stack.mesh.address_lt2, stack.mesh.el_address, app_key_idx,
                                    model_id)
    else:
        btp.mesh_cfg_model_app_bind(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, app_key_idx,
                                    model_id)

    return stack.mesh.status == 0x00


def hdl_wid_23(params: WIDParams):
    """
    Implements: SEND_SEGMENTED_DATA
    description: Please send a multiple packet long segmented access message encrypted with an application key with
                 source address 0x0002, destination address 0x0001 and Not Zero TTL.
    """
    if re.search('not zero ttl', params.description, re.IGNORECASE):
        ttl = 0xff
    else:
        ttl = 0

    # This pattern is matching source and destination addresses
    pattern = re.compile(
        r'(source\saddress|destination\saddress)\s+([0][xX][0-9a-fA-F]+)')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_23.__name__)
        return False

    params = dict(params)

    btp.mesh_model_send(int(params.get('source address'), 16),
                        int(params.get('destination address'), 16),
                        'ff' * 24, ttl)
    return True


def hdl_wid_24(_: WIDParams):
    """
    Implements: CONFIRM_CLOSE_LINK
    description: Please confirm Link Close was received
    """
    stack = get_stack()

    if stack.mesh.last_seen_prov_link_state.data is None:
        logging.error("The link state is None")
        return False

    (state, bearer) = stack.mesh.last_seen_prov_link_state.data

    if state == 'closed':
        return True
    return False


def hdl_wid_26(_: WIDParams):
    """
    Implements: CONFIRM_RFU_BEARER_OPCODE
    description: Please confirm invalid bearer opcode
    """
    stack = get_stack()

    rsp = bool(stack.mesh.prov_invalid_bearer_rcv.data)
    # Cleanup
    stack.mesh.prov_invalid_bearer_rcv.data = False
    return rsp


def hdl_wid_30(params: WIDParams):
    """
    Implements: CONFIRM_NOT_NETWORK_DATA
    description: Please confirm the IUT has ignored the following network
                 packet = %s
    """
    stack = get_stack()

    stack.mesh.net_recv_ev_store.data = False

    if stack.mesh.net_recv_ev_data.data is None:
        return True

    # This pattern is matching Time to Live (TTL) value, Control (CTL),
    # Source (SRC) Destination (DST) and Payload of the network packet
    # to be received
    pattern = re.compile(r'(TTL|CTL|SRC|DST|TransportPDU)\\:'
                         r'\s+\[([0][xX][0-9a-fA-F]+)\\]')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_30.__name__)
        return False

    params = dict(params)

    # Normalize parameters for comparison
    pdu = hex(int(params['TransportPDU'], 16))
    ttl = int(params.get('TTL'), 16)
    ctl = int(params.get('CTL'), 16)
    src = int(params.get('SRC'), 16)
    dst = int(params.get('DST'), 16)

    (recv_ttl, recv_ctl, recv_src, recv_dst, recv_pdu) = \
        stack.mesh.net_recv_ev_data.data
    recv_pdu = hex(int(recv_pdu, 16))

    if pdu == recv_pdu and ttl == recv_ttl and ctl == recv_ctl \
            and src == recv_src and dst == recv_dst:
        logging.error("%s Network Packet received!", hdl_wid_30.__name__)
        return False
    return True


def hdl_wid_33(_: WIDParams):
    """
    Implements:
    description: 'Please start create link and provisioning.
                  PTS will broadcast unprovisioned device beacon with UUID = TSPX_device_uuid value'
    """
    stack = get_stack()
    uuid = stack.mesh.dev_uuid
    addr = 0x0002
    attention_duration = 0x00

    if not stack.mesh.is_initialized:
        btp.mesh_config_prov()
        btp.mesh_start()

        if stack.mesh.iut_is_provisioner:
            btp.mesh_prov_node()

    btp.mesh_provision_adv(uuid, addr, attention_duration)
    return True


def hdl_wid_34(_: WIDParams):
    """
    Implements: description: 'Please confirm IUT did not receive link ack, so it will fail. Click Yes if it is not
    received. Otherwise, click No.'
    """
    return True


def hdl_wid_35(params: WIDParams):
    """
    Implements: CONFIRM_TRANSPORT_DATA
    description: Please confirm the following transport packet was received: %s
    """
    stack = get_stack()

    # FIXME: stack.mesh.net_recv_ev_store.data = False

    if stack.mesh.net_recv_ev_data.data is None:
        return False

    # This pattern is matching Time to Live (TTL) value, Control (CTL),
    # Source (SRC) and Destination (DST)
    pattern = re.compile(r'(TTL|CTL|SRC|DST):\s+\[([0][xX][0-9a-fA-F]+)]')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_35.__name__)
        return False

    params = dict(params)

    # Normalize parameters for comparison
    ttl = int(params.get('TTL'), 16)
    ctl = int(params.get('CTL'), 16)
    src = int(params.get('SRC'), 16)
    dst = int(params.get('DST'), 16)

    (recv_ttl, recv_ctl, recv_src, recv_dst, recv_pdu) = \
        stack.mesh.net_recv_ev_data.data

    if ttl == recv_ttl and ctl == recv_ctl and src == recv_src \
            and dst == recv_dst:
        return True
    return False


def hdl_wid_36(params: WIDParams):
    """
    Implements: SEND_UNSEGMENTED_DATA
    description: Please send the unsegmented packet encrypted with application
                 key with source address 0x%04X and destination address 0x%04X
    """

    # This pattern is matching source and destination addresses
    pattern = re.compile(
        r'(source\saddress|destination\saddress)\s+([0][xX][0-9a-fA-F]+)')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_36.__name__)
        return False

    params = dict(params)

    btp.mesh_model_send(int(params.get('source address'), 16),
                        int(params.get('destination address'), 16),
                        'ff' * 2)
    return True


def hdl_wid_37(_: WIDParams):
    """
    Implements: IUT_CONFIRM_ATTENTION_TIMER_STATE
    description: Please confirm IUT Attention Timer state of its primary
                 Element is 0x00.
    """
    stack = get_stack()

    return stack.mesh.wait_for_prov_link_close(90)


def hdl_wid_39(params: WIDParams):
    """
    Implements: CONFIRM_TRANSPORT_SEGMENTDATA
    description: Please confirm you can decrypt the transport packet with
                 destination address : 0x%04X
    """
    stack = get_stack()

    # This pattern is destination addresses
    pattern = re.compile(r'(address)\s+:\s+([0][xX][0-9a-fA-F]+)')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_39.__name__)
        return False

    params = dict(params)

    if not stack.mesh.net_recv_ev_data.data:
        logging.error("No data received")
        return False

    (recv_ttl, recv_ctl, recv_src, recv_dst, recv_pdu) = \
        stack.mesh.net_recv_ev_data.data

    if int(params.get('address'), 16) != recv_dst:
        logging.error("Destination address does not match")
        return False

    stack.mesh.net_recv_ev_data.data = None
    stack.mesh.model_recv_ev_data.data = None

    return True


def hdl_wid_40(_: WIDParams):
    """
    Implements: ASK_MODEL_SUPPORT
    description: Please click Yes if Configuration model and Health model are
                 supported.
    """
    return True


def hdl_wid_43(_: WIDParams):
    """
    Implements: SEND_DATA_INVALID_KEY
    description: PTS will send a message with invalid key. No response is
                 expected.
    """
    return True


def hdl_wid_44(params: WIDParams):
    """
    Implements: SEND_SEGMENTED_DATA_VIRTUAL
    description: Please send a segmented message encrypted with an application
                 key with source address 0x%04X and destination label %s
                 (address 0x%04X)
    """

    # This pattern is matching source and destination label addresses
    pattern = re.compile(
        r'(source\saddress|\(address)\s+([0][xX][0-9a-fA-F]+)')
    value = value = re.findall(r'(destination\slabel)\s+([0-9a-fA-F]+)', params.description)[0][1]
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_44.__name__)
        return False

    params = dict(params)

    # Add virtual address before sending a message. If it was added before, reference will be
    # incremented.
    addr = btp.mesh_va_add(value)
    if (addr != int(params.get('(address'), 16)):
        logging.error("%s Generated virtual address (%s) doesn't match the provided one (%s)",
                      hdl_wid_44.__name__, addr, int(params.get('(address'), 16))
        return False

    btp.mesh_model_send(int(params.get('source address'), 16),
                        int(params.get('(address'), 16),
                        value)

    # Remove virtual address after sending a message. If it was added before, reference will be
    # decremented.
    btp.mesh_va_del(value)
    return True


def hdl_wid_45(_: WIDParams):
    """
    Implements: IUT_CLEAR_REPLAY_PROTECTION_CACHE
    description: Please clear replay protection list cache.
    """
    btp.mesh_rpl_clear()
    return True


def hdl_wid_46(_: WIDParams):
    """
    Implements: IUT_SEND_UNPROVISONED_BEACONS
    description: Please order IUT to send unprovisioned device beacons with
                 UUID set to TSPX_device_uuid.
    """
    stack = get_stack()

    if stack.mesh.is_provisioned.data:
        btp.mesh_reset()

    if not stack.mesh.is_initialized:
        btp.mesh_config_prov()
        btp.mesh_start()
    return True


def hdl_wid_51(params: WIDParams):
    """
    description: Please confirm you can decode the control transport packet with
                 destination address : 0x%04X
    """
    stack = get_stack()

    # This pattern is destination addresses
    pattern = re.compile(r'(address)\s+:\s+([0][xX][0-9a-fA-F]+)')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_39.__name__)
        return False

    params = dict(params)

    if not stack.mesh.net_recv_ev_data.data:
        logging.error("No data received")
        return False

    (recv_ttl, recv_ctl, recv_src, recv_dst, recv_pdu) = \
        stack.mesh.net_recv_ev_data.data

    if int(params.get('address'), 16) != recv_dst:
        logging.error("Destination address does not match")
        return False
    return True


def hdl_wid_52(params: WIDParams):
    """
    Implements: CONFIRM_TRANSPORT_SEGMENTDATA
    :desccription: Please confirm the following transport packet was not processed with
                   destination address : 0x%04X
    :return:
    """
    stack = get_stack()

    # This pattern is destination addresses
    pattern = re.compile(r'(address)\s+\:\s+([0][xX][0-9a-fA-F]+)')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_39.__name__)
        return False

    params = dict(params)

    if not stack.mesh.model_recv_ev_data.data:
        logging.error("No data received")
        return True

    (recv_src, recv_dst, recv_pdu) = \
        stack.mesh.model_recv_ev_data.data

    if int(params.get('address'), 16) == recv_dst:
        logging.error("Destination address match")
        return False

    stack.mesh.net_recv_ev_data.data = None
    stack.mesh.model_recv_ev_data.data = None

    return True


def hdl_wid_53(_: WIDParams):
    return True


def hdl_wid_55(_: WIDParams):
    return True


def hdl_wid_56(params: WIDParams):
    """
    description: Please send Link Close message with the Reason field set to 0x02.
    """
    # Reason 0x02 is fail, which IUT will do on it's own
    return True


def hdl_wid_81(_: WIDParams):
    """
    Implements: IUT_ADVERTISE_UNPROVISIONED_STATE
    description: Please order IUT to advertise Connectable Advertising PDU for
                 Mesh Provisioning Service.
    """
    stack = get_stack()
    if stack.mesh.is_provisioned.data:
        btp.mesh_reset()

    if not stack.mesh.is_initialized:
        btp.mesh_config_prov()
        btp.mesh_start()
    return True


def hdl_wid_83(_: WIDParams):
    """
    description: Please let PB-GATT client initiate a GATT connection to the PTS.
    """
    # TODO: this will need to (probably) be changed for MESH/CL/MPXS/BV-YY-C
    # (MESH/CL/MPXS/BV-09-C), to use btp.mesh_proxy_connect().
    btp.mesh_proxy_connect()

    return True


def hdl_wid_85(_: WIDParams):
    return True


def hdl_wid_90(_: WIDParams):
    """
    Implements: IUT_SEND_SECURE_NETWORK_BEACON
    description: Please order IUT to send secure network beacon to the PTS.
                 PTS will wait for
    """
    stack = get_stack()

    return bool(stack.mesh.is_provisioned.data)


def hdl_wid_94(_: WIDParams):
    """
    Implements: IUT_SEND_SECURE_NETWORK_BEACON_WITH_FLAGS
    description: Please order IUT to send a secure network beacon with Key
                 Refresh Flag set to %d and IV Update Flag set to %d
    """
    return True


def hdl_wid_95(_: WIDParams):
    """
    Please order IUT to send private beacon to the PTS. PTS will wait for 60 seconds
    """
    return True


def hdl_wid_96(_: WIDParams):
    """
    Implements:
    description: Click 'Yes' if IUT received secure network beacon. Otherwise click 'No'.
    """
    return True


def hdl_wid_97(_: WIDParams):
    """
    Implements:
    description: Click 'Yes' if IUT received private beacon. Otherwise click 'No'.
    """
    return True


def hdl_wid_98(_: WIDParams):
    """
    Implements:
    description: Please order IUT to send a private beacon with Key Refresh Flag
                 set to 0 and IV Update Flag set to 0
    """

    return True


def hdl_wid_103(_: WIDParams):
    """
    Implements: CONFIRM_INVALID_DATA
    description: Please confirm the invalid data is not written to handle = %s.
    """
    # Mesh Provisioning data in
    attr = btp.gatts_get_attrs(type_uuid='2adb')
    if not attr:
        return False

    (handle, permission, type_uuid) = attr.pop()
    if not permission & Perm.write:
        return False

    # Mesh Provisioning data out
    attr = btp.gatts_get_attrs(type_uuid='2adc')
    if not attr:
        return False

    (handle, permission, type_uuid) = attr.pop()
    if permission & Perm.write:
        return False
    return True


def hdl_wid_201(_: WIDParams):
    """
    Implements: IUT_GENERATE_SECURE_NETWORK_BEACON
    description: Order IUT to generate a non-connectable Secure Network beacon
                 (Mesh Beacon with Beacon type = 0x01).
    """
    stack = get_stack()

    return bool(stack.mesh.is_provisioned.data)


def hdl_wid_202(_: WIDParams):
    """
    Implements: IUT_GENERATE_UPDATE_IN_PROGRESS_SECURE_NETWORK_BEACON
    description: Order IUT to enter the 'IV Update in Progress' state and set
                 the 'IV Update in progress' flag in the secure network beacon.
                 Click OK when ready.
    """

    btp.mesh_iv_update_test_mode(True)
    btp.mesh_iv_update_toggle()
    return True


def hdl_wid_203(_: WIDParams):
    """
    Implements: IUT_ACCEPT_AND_SEND_IV_INDEX42_SECURE_NETWORK_BEACON
    description: Order IUT to power up and accept secure network beacon with IV
                 index = n+42 and the IV update flag set to 0, and to transmit
                 secure network beacons with the received IV values. Click OK
                 when IUT is ready.
    """
    stack = get_stack()

    return bool(stack.mesh.is_provisioned.data)


def hdl_wid_204(_: WIDParams):
    """
    Implements: IUT_ACCEPT_MESH_MESSAGE_IN_PROGRESS_STATE
    description: Click OK when IUT is ready to accept Mesh messages with old IV
                 Index (m - 1) and new IV index (m).
    """
    return True


def hdl_wid_205(_: WIDParams):
    """
    Implements: IUT_SEND_SEGMENTATION_MESH_MESSAGE_IN_PROGRESS_STATE
    description: Order IUT to prepare large size of composition data that can
                 be sent as fragmented packets to the PTS. During IV Update in
                 Progress state PTS will hold acknowledgment response and
                 beacon IV update in progress flag on. Click OK when it is
                 ready.
    """
    return True


def hdl_wid_210(_: WIDParams):
    """
    Implements: IUT_REMOVE_SECURITY_INFO
    description: Order IUT to remove all shared security information since this
                 test case is run on different network other than primary
                 network. PTS will start provisioning IUT to different subnet.
                 Click OK when ready.
    """
    stack = get_stack()

    if stack.mesh.is_provisioned.data is False:
        btp.mesh_config_prov()
        btp.mesh_start()
        return True
    return False


def hdl_wid_217(_: WIDParams):
    """
    Implements: IUT_GENERATE_SECURE_NETWORK_BEACON_MORE96_INDEX_42
    description: Please make sure IUT has been in Normal Operation state for
                 more than 96 hours. PTS will verify IUT can ignore Secure
                 Network beacons with an IV Index greater than last known IV
                 Index plus 42. Order IUT to generate Secure Network beacons.
    """
    stack = get_stack()

    if not stack.mesh.is_iv_test_mode_enabled.data:
        btp.mesh_iv_update_test_mode(True)
    return True


def hdl_wid_219(_: WIDParams):
    """
    Implements: IUT_GENERATE_SECURE_NETWORK_BEACON_WRONG_SUBNET
    description: PTS will verify IUT, on a primary subnet, can ignore Secure
                 Network beacons from other subnets. Order IUT to generate
                 Secure Network beacons.
    """
    stack = get_stack()

    if stack.mesh.is_provisioned.data:
        return True
    return False


def hdl_wid_220(_: WIDParams):
    """
    Implements: IUT_GENERATE_SECURE_NETWORK_BEACON_INVALID_INDEX
    description: PTS will verify IUT can ignore Secure Network beacons with IV
                 Index values that cannot be accepted. Order IUT to generate
                 Secure Network beacons.
    """
    return True


def hdl_wid_221(_: WIDParams):
    """
    Implements: IUT_READY_FOR_UPDATE_IN_PROGRESS_SECURE_NETWORK_BEACON
    description: The Lower Tester will advertise a new Secure Network beacon
                 with the IV Update Flag set to 1, IV Index incremented by 1
                 (new IV Index m = n + 1). Click OK when IUT is ready
    """
    stack = get_stack()

    if not stack.mesh.is_iv_test_mode_enabled.data:
        btp.mesh_iv_update_test_mode(True)
    return True


def hdl_wid_222(_: WIDParams):
    """
    Implements: IUT_GENERATE_NORMAL_STATE_NETWORK_BEACON
    description: Order IUT to send a Secure Network beacon from the IUT showing
                 it is in Normal Operation state with the IV Update flag set to
                 0 and the IV Index set to the new IV Index (m). Click OK when
                 ready
    """

    btp.mesh_iv_update_toggle()

    return True


def hdl_wid_223(_: WIDParams):
    """
    Implements: IUT_DEACTIVIATE_IV_UPDATE_TEST_MODE
    description: Please order IUT to deactivate IV update test mode in oder to
                 set it to a state where it cannot accept a new IV Update
                 procedure for at least 96 hours
    """

    btp.mesh_iv_update_test_mode(False)
    return True


def hdl_wid_224(_: WIDParams):
    """
    description: Order IUT to generate a non-connectable private beacon
                 (Mesh Beacon with Beacon type = 0x02).
    """
    stack = get_stack()

    return bool(stack.mesh.is_provisioned.data)


def hdl_wid_225(_: WIDParams):
    """
    description: Order IUT to enter the 'IV Update in Progress' state and set
                 the 'IV Update in progress' flag in the private beacon.
                 Click OK when ready.
    """
    btp.mesh_iv_update_test_mode(True)
    btp.mesh_iv_update_toggle()
    return True


def hdl_wid_226(_: WIDParams):
    """
    description: Order IUT to send a private beacon from the IUT showing
                 it is in Normal Operation state with the IV Update flag set to
                 0 and the IV Index set to the new IV Index (m).
                 Click OK when ready
    """

    btp.mesh_iv_update_toggle()
    return True


def hdl_wid_227(_: WIDParams):
    """
    description: Order IUT to power up and accept private beacon with
                 IV index = n+42 and the IV update flag set to 0,
                 and to transmit private beacons with the received IV values.
                 Click OK when IUT is ready.
    """
    return True


def hdl_wid_229(_: WIDParams):
    """
    description: Please make sure IUT has been in Normal Operation state for
                 more than 96 hours. PTS will verify IUT can ignore Private
                 beacons with an IV Index greater than last known IV Index plus
                 42. Order IUT to generate Private beacons.
    """
    stack = get_stack()

    if not stack.mesh.is_iv_test_mode_enabled.data:
        btp.mesh_iv_update_test_mode(True)
    return True


def hdl_wid_230(_: WIDParams):
    """
    description: PTS will verify IUT, on a primary subnet, can ignore Private
                 beacons from other subnets. Order IUT to generate
                 Private beacons.
    """
    stack = get_stack()

    if stack.mesh.is_provisioned.data:
        return True
    return False


def hdl_wid_231(_: WIDParams):
    """
    description: The Lower Tester will advertise a new Private beacon with the
                 IV Update Flag set to 1, IV Index incremented by 1
                 (new IV Index m = n + 1). Click OK when IUT is ready
    """
    stack = get_stack()

    if not stack.mesh.is_iv_test_mode_enabled.data:
        btp.mesh_iv_update_test_mode(True)
    return True


def hdl_wid_232(_: WIDParams):
    """
    description: PTS will verify IUT can ignore Private beacons with IV Index
                 values that cannot be accepted. Order IUT to generate
                 Private beacons.
    """
    stack = get_stack()

    if not stack.mesh.is_iv_test_mode_enabled.data:
        btp.mesh_iv_update_test_mode(True)
    return True


def hdl_wid_234(_: WIDParams):
    """
    Implements:
    description: Please confirms that the IUT receives the beacon with iv index
                 set to 12
    """
    return True


def hdl_wid_260(_: WIDParams):
    """
    Implements:
    description: Please start another PTS and run Lower Tester 2 test case which
                 is the node that has been rejected and set the correct TSPX_device_uuid
                 value for tester 2 which is different than the Lower Tester 1.
                 Please have the IUT provision both testers to share the same network
                 security credentials. Click OK when ready.
    """
    return True


def hdl_wid_261(_: WIDParams):
    """
    Implements:
    description: This is Lower Tester 2 acting as a node that has been rejected.
                 Please set the correct TSPX_device_uuid value before running this
                 test case for IUT to start provisioning these two testers to share
                 the same network security credential. Click OK when ready.
    """
    return True


def hdl_wid_262(_: WIDParams):
    """
    Implements: KEY_REFRESH_READY_FOR_ROUND2
    description: Press OK when tester and IUT is ready to go to the second
                 round of key refresh
    """
    return True


def hdl_wid_268(_: WIDParams):
    """
    Implements: KEY_REFRESH_READY
    description: Press OK when IUT is ready for Key Refresh Procedure
    """
    return True


def hdl_wid_273(_: WIDParams):
    """
    Implements:
    description: Please confirm that IUT received a Mesh message, NID: 0x37
    """
    return True


def hdl_wid_274(_: WIDParams):
    """
    Implements: KEY_REFRESH_WAIT_FOR_INVALID_MSG
    description: Lower Tester will send an invalid Mesh message in 5 sec.
                 See Output Log for details
    """
    return True


def hdl_wid_276(_: WIDParams):
    """
    Implements:
    description: Please send NetKey Update.
    """
    stack = get_stack()

    net_key_idx = 0x0000
    net_key = '00000000000000000000000000000001'

    btp.mesh_cfg_netkey_update(stack.mesh.net_idx, stack.mesh.address_lt1, net_key, net_key_idx)
    btp.mesh_cfg_netkey_update(stack.mesh.net_idx, stack.mesh.address_iut, net_key, net_key_idx)

    return stack.mesh.status == 0x00


def hdl_wid_277(_: WIDParams):
    """
    Implements:
    description: Please send AppKey Update.
    """
    stack = get_stack()

    app_key_up = '00000000000000000000000000000001'
    app_key_idx = 0x0000

    btp.mesh_cfg_appkey_update(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index, app_key_up,
                               app_key_idx)
    if stack.mesh.status != 0x00:
        return False

    if len(stack.mesh.nodes_expected.data) == 1:
        btp.mesh_cfg_appkey_update(stack.mesh.net_idx, stack.mesh.address_iut, stack.mesh.net_key_index, app_key_up,
                                   app_key_idx)

    return stack.mesh.status == 0x00


def hdl_wid_280(_: WIDParams):
    """
    Implements:
    description: Waiting 5 seconds to initiate phase 1 to Friend Node.
    """
    return True


def hdl_wid_281(_: WIDParams):
    """
    Implements:
    description: Waiting 15 seconds to initiate phase 2.
    """
    return True


def hdl_wid_285(_: WIDParams):
    """
    Implements: KEY_REFRESH_READY_SKIP_PAHSE_2
    description: Press OK when IUT is ready for Key Refresh Procedure with
                 skipping phase 2
    """
    return True


def hdl_wid_288(_: WIDParams):
    """
    Implements:
    description: Waiting for Mesh Private Beacon with Key Refresh On and Iv Update Off.
    """

    stack = get_stack()
    phase = 0x02
    net_key_index = 0x0000
    net_idx = 0x0000

    btp.mesh_priv_beacon_set(stack.mesh.address_iut, 1, 0)

    btp.mesh_cfg_krp_set(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index, phase)
    btp.mesh_cfg_krp_set(net_idx, stack.mesh.address_iut, net_key_index, phase)

    return True


def hdl_wid_289(_: WIDParams):
    """
    Implements:
    description: Waiting for Mesh Private Beacon with Key Refresh Off and Iv Update Off.
    """
    stack = get_stack()
    phase = 0x03
    net_key_index = 0x0000
    net_idx = 0x0000

    btp.mesh_cfg_krp_set(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index, phase)
    btp.mesh_cfg_krp_set(net_idx, stack.mesh.address_iut, net_key_index, phase)

    return True


def hdl_wid_303(_: WIDParams):
    """
    Implements:
    description:
    """

    btp.mesh_lpn(True)
    return True


def hdl_wid_304(_: WIDParams):
    """
    Implements:
    description: Please click OK to send Friend Poll message.
    """
    return True


def hdl_wid_308(_: WIDParams):
    """
    Implements:
    description:
    """

    btp.mesh_lpn_poll()
    return True


def hdl_wid_310(_: WIDParams):
    """
    Implements:
    description: Send Mesh message to Friend Node from Lower Tester 2.
                 Lower Tester 1 will not send the Friend Poll Message to the
                 IUT for twice the PollTimeout time. IUT should remove the
                 Lower Tester 1 as a Friend
    """
    return True


def hdl_wid_312(_: WIDParams):
    """
    Implements:
    description:
    """

    btp.mesh_lpn_poll()
    return True


def hdl_wid_314(_: WIDParams):
    """
    Implements:
    description:
    """

    btp.mesh_lpn_poll()
    return True


def hdl_wid_315(_: WIDParams):
    """
    Implements:
    description:
    """
    btp.mesh_lpn(True)
    return True


def hdl_wid_318(_: WIDParams):
    """
    Implements:
    description: Please click OK to send partial segments of segmented
                 messages to IUT.
    """
    return True


def hdl_wid_319(_: WIDParams):
    """
    Implements:
    description: Click OK to send Mesh messages to IUT(Friend Node).
    """
    return True


def hdl_wid_324(_: WIDParams):
    """
    Implements:
    description: Lower Tester 2 is waiting for IUT to send Friend Clear
                 message.
    """
    return True


def hdl_wid_326(_: WIDParams):
    """
    Implements:
    description:
    """

    btp.mesh_lpn(False)
    return True


def hdl_wid_329(_: WIDParams):
    """
    Implements:
    description: Click OK to send Friend Timeout Get Message after Lower
                 Tester 1 and IUT established friendship.
    """
    return True


def hdl_wid_346(_: WIDParams):
    """
    Implements: IUT_SEND_FRIEND_SUBSCRIPTION_LIST_ADD
    description: Please send Friend Subscription List Add message to Lower
                 Tester.
    """
    stack = get_stack()
    group_address = MeshVals.subscription_addr_list1

    btp.mesh_lpn_subscribe(group_address)
    stack.mesh.lpn_subscriptions.append(group_address)
    return True


def hdl_wid_347(_: WIDParams):
    """
    Implements: IUT_SEND_FRIEND_SUBSCRIPTION_LIST_REMOVE
    description: Please send Friend Subscription List Remove message to Lower
                 Tester.
    """
    stack = get_stack()
    group_address = MeshVals.subscription_addr_list1

    # Subscribe if not
    if group_address not in stack.mesh.lpn_subscriptions:
        btp.mesh_lpn_subscribe(group_address)
        stack.mesh.lpn_subscriptions.append(group_address)
        time.sleep(10)  # Give some time to subscribe

    btp.mesh_lpn_unsubscribe(group_address)
    stack.mesh.lpn_subscriptions.remove(group_address)
    return True


def hdl_wid_353(_: WIDParams):
    return True


def hdl_wid_354(_: WIDParams):
    return True


def hdl_wid_356(_: WIDParams):
    return True


def hdl_wid_357(_: WIDParams):
    return True


def hdl_wid_361(_: WIDParams):
    return True


def hdl_wid_366(_: WIDParams):
    return True


def hdl_wid_367(_: WIDParams):
    return True


def hdl_wid_368(_: WIDParams):
    """
    Implements:
    description: Please confirm that IUT received the mesh packet to LT1.
    """
    return True


def hdl_wid_371(_: WIDParams):
    """
    Implements:
    description: Press OK when IUT is ready to receive Beacon (IV Update flag set to 0)
    """
    return True


def hdl_wid_372(_: WIDParams):
    """
    Implements:
    description: Please confirm that IUT ignores Proxy Configuration message.
    """
    return True


def hdl_wid_373(_: WIDParams):
    """
    Implements:
    description: Received Node Identity.Wait for 60 seconds.After that, IUT expect to stop advertising Node Identity
    """
    return True


def hdl_wid_394(_: WIDParams):
    """
    Implements:
    description: Please start advertising the Mesh Proxy Service with Node Identity.
    """
    btp.mesh_proxy_identity()
    return True


def hdl_wid_395(_: WIDParams):
    """
    Implements:
    description: Please send Proxy Solicitation.
    """
    btp.mesh_proxy_solicit()
    return True


def hdl_wid_423(_: WIDParams):
    """
    Implements:
    description: PTS expects IUT not to send DIRECTED_PROXY_CAPABILITIES_STATUS message.
    """
    return True


def hdl_wid_500(params: WIDParams):
    """
    Implements:
    description: Waiting for Composition Data Get Request.
    """
    stack = get_stack()
    page = 0xFF

    if not stack.mesh.iut_is_provisioner:
        return True

    for node_uuid in stack.mesh.nodes_expected.data:
        stack.mesh.wait_for_node_added_uuid(timeout=60, uuid=node_uuid)

    if len(stack.mesh.nodes_expected.data) == 1 or not bool('LT2' in params.test_case_name):
        btp.mesh_composition_data_get(stack.mesh.net_idx, stack.mesh.address_lt1, page)
    else:
        btp.mesh_composition_data_get(stack.mesh.net_idx, stack.mesh.address_lt2, page)

    return True


def hdl_wid_504(_: WIDParams):
    """
    Implements:
    description: Please send Config Default TTL Get.
    """
    stack = get_stack()

    if not stack.mesh.iut_is_provisioner:
        return True

    btp.mesh_cfg_default_ttl_get(stack.mesh.net_idx, stack.mesh.address_lt1)

    return True


def hdl_wid_505(_: WIDParams):
    """
    Implements:
    description: Please send Config Default TTL Set.
    """
    stack = get_stack()
    val = 0x00

    if not stack.mesh.iut_is_provisioner:
        return True

    btp.mesh_cfg_default_ttl_set(stack.mesh.net_idx, stack.mesh.address_lt1, val)
    return True


def hdl_wid_506(_: WIDParams):
    """
    Implements:
    description: Please confirm the TTL value = 0x0.
    """
    stack = get_stack()

    return stack.mesh.status == 0x00


def hdl_wid_509(params: WIDParams):
    """
    Implements:
    description: Please confirm the [...] value = 0x0.
    """
    stack = get_stack()

    pattern = re.compile(r'value\s=\s+([0-9a-fA-F]+)')
    val = pattern.findall(params.description)
    if not val:
        logging.error("%s parsing error", hdl_wid_509.__name__)
        return False

    return stack.mesh.status == int(val[0], 16)


def hdl_wid_514(params: WIDParams):
    """
    Implements:
    description:
    """
    stack = get_stack()

    if not stack.mesh.iut_is_provisioner:
        return True

    if "Config GATT Proxy Get" in params.description:
        btp.mesh_cfg_gatt_proxy_get(stack.mesh.net_idx, stack.mesh.address_lt1)
        return True

    if "Config GATT Proxy Set" in params.description:
        val = 0x00
        btp.mesh_cfg_gatt_proxy_set(stack.mesh.net_idx, stack.mesh.address_lt1, val)
        return True

    if "Config Model Subscription" in params.description:
        sub_address = 0xc000
        model_id = 0x0000

        if "Virtual Address Add" in params.description:
            stack.mesh.model_data = [stack.mesh.el_address, int(stack.mesh.dev_uuid, 16), model_id]

            btp.mesh_cfg_model_sub_va_add(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, model_id,
                                          stack.mesh.dev_uuid)
            return stack.mesh.status == 0x00

        if "Virtual Address Delete" in params.description:
            stack.mesh.model_data = [stack.mesh.el_address, int(stack.mesh.dev_uuid, 16), model_id]

            btp.mesh_cfg_model_sub_va_del(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, model_id,
                                          stack.mesh.dev_uuid)
            return stack.mesh.status == 0x00

        if "Virtual Address Overwrite" in params.description:
            stack.mesh.model_data = [stack.mesh.el_address, int(stack.mesh.dev_uuid, 16), model_id]

            btp.mesh_cfg_model_sub_va_ovw(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, model_id,
                                          stack.mesh.dev_uuid)
            return stack.mesh.status == 0x00

        if "Add" in params.description:
            stack.mesh.model_data = [stack.mesh.el_address, sub_address, model_id]

            btp.mesh_cfg_model_sub_add(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, sub_address,
                                       model_id)
            return stack.mesh.status == 0x00

        if "Delete All" in params.description:
            stack.mesh.model_data = [stack.mesh.el_address, model_id]

            btp.mesh_cfg_model_sub_del_all(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, model_id)
            return stack.mesh.status == 0x00

        if "Delete" in params.description:
            stack.mesh.model_data = [stack.mesh.el_address, sub_address, model_id]

            btp.mesh_cfg_model_sub_del(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, sub_address,
                                       model_id)
            return stack.mesh.status == 0x00

        if "Overwrite" in params.description:
            stack.mesh.model_data = [stack.mesh.el_address, sub_address, model_id]

            btp.mesh_cfg_model_sub_ovw(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, sub_address,
                                       model_id)
            return stack.mesh.status == 0x00

    if "Config Vendor Model Subscription Get" in params.description:
        model_id = 0x1234
        cid = 0x05F1
        el_address = 0x0001
        stack.mesh.model_data = [el_address, cid | model_id << 16]

        btp.mesh_cfg_model_sub_vnd_get(stack.mesh.net_idx, stack.mesh.address_lt1, el_address, model_id, cid)
        return stack.mesh.status == 0x00

    if "Config SIG Model Subscription Get " in params.description:
        model_id = 0x0001
        el_address = 0x0001
        stack.mesh.model_data = [el_address, model_id]

        btp.mesh_cfg_model_sub_get(stack.mesh.net_idx, stack.mesh.address_lt1, el_address, model_id)
        return stack.mesh.status == 0x00

    if "AppKey Add" in params.description:
        app_key = '0123456789abcdef0123456789fedcba'
        app_key_idx = 0x0001

        stack.mesh.model_data = [stack.mesh.net_key_index, app_key_idx, hex(int(app_key, 16))]
        btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_lt1,
                                stack.mesh.net_key_index, app_key, app_key_idx)
        return stack.mesh.status == 0x00

    if "AppKey Update" in params.description:
        app_key = '0123456789abcdef0123456789fedcba'
        app_key_up = '0123456789abcdef0123456789fedcbc'
        app_key_idx = 0x0001

        stack.mesh.model_data = [stack.mesh.net_key_index, app_key_idx, int(app_key_up, 16)]
        btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_lt1,
                                stack.mesh.net_key_index, app_key, app_key_idx)
        btp.mesh_cfg_appkey_update(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index, app_key_up,
                                   app_key_idx)
        logging.debug("Status = 0x%2x", stack.mesh.status)
        return True  # status is not checked because PTS returned status != 0x00

    if "AppKey Delete" in params.description:
        pattern = re.compile(r'(NetKey\sindex|AppKey\sindex)\s+([0][xX][0-9a-fA-F]+)')
        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_514.__name__)
            return False
        params = dict(params)

        net_key_idx = int(params.get('NetKey index'), 16)
        app_key_idx = int(params.get('AppKey index'), 16)

        btp.mesh_cfg_appkey_del(stack.mesh.net_idx, stack.mesh.address_lt1, net_key_idx, app_key_idx)

        logging.debug("Status = 0x%2x", stack.mesh.status)
        return True  # status is not checked because PTS returned status != 0x00

    if "AppKey Get" in params.description:
        pattern = re.compile(r'(NetKey\sindex)\s+([0][xX][0-9a-fA-F]+)')
        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_514.__name__)
            return False
        params = dict(params)

        net_key_idx = int(params.get('NetKey index'), 16)

        btp.mesh_cfg_appkey_get(stack.mesh.net_idx, stack.mesh.address_lt1, net_key_idx)
        logging.debug("Status = 0x%2x", stack.mesh.status)
        return True  # status is not checked because PTS returned status != 0x00

    if "Model App Bind" in params.description:
        app_key_idx = 0x0000
        model_id = 0x0002
        app_key = '0123456789abcdef0123456789fedcba'

        btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_lt1,
                                stack.mesh.net_key_index, app_key, app_key_idx)

        btp.mesh_cfg_model_app_bind(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, app_key_idx,
                                    model_id)

        stack.mesh.model_data = [stack.mesh.el_address, app_key_idx, model_id]

        return stack.mesh.status == 0x00

    if "Model App Unbind" in params.description:
        app_key_idx = 0x0000
        model_id = 0x0002
        app_key = '0123456789abcdef0123456789fedcba'

        btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_lt1,
                                stack.mesh.net_key_index, app_key, app_key_idx)
        btp.mesh_cfg_model_app_bind(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, app_key_idx,
                                    model_id)
        stack.mesh.model_data = [stack.mesh.el_address, app_key_idx, model_id]

        btp.mesh_cfg_model_app_unbind(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, app_key_idx,
                                      model_id)

        return stack.mesh.status == 0x00

    if "SIG Model App Get" in params.description:
        model_id = 0x0002
        stack.mesh.model_data = [stack.mesh.el_address, model_id]

        btp.mesh_cfg_model_app_get(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, model_id)

        return stack.mesh.status == 0x00

    if "Vendor Model App Get" in params.description:
        model_id = 0x1234
        cid = 0x05F1
        stack.mesh.model_data = [stack.mesh.el_address, model_id, cid]

        btp.mesh_cfg_model_app_vnd_get(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.el_address, model_id, cid)

        return True

    if "Network Transmit Get" in params.description:
        btp.mesh_cfg_net_transmit_get(stack.mesh.net_idx, stack.mesh.address_lt1)

        return True

    if "Network Transmit Set" in params.description:
        transmit = 0x01

        btp.mesh_cfg_net_transmit_set(stack.mesh.net_idx, stack.mesh.address_lt1, transmit)

        return True

    if "Node Identity Set" in params.description:
        pattern = re.findall(r'\s+([0-9a-fA-F]+)', params.description)
        identity = int(pattern[0], 16)

        btp.mesh_cfg_node_idt_set(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index, identity)

        return stack.mesh.status == 0x00 and stack.mesh.model_data == identity

    if "Node Identity Get" in params.description:
        identity = 0x01

        btp.mesh_cfg_node_idt_get(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index)

        return stack.mesh.status == 0x00 and stack.mesh.model_data == identity

    if "Low Power Node PollTimeout Get" in params.description:
        pattern = re.compile(r'(address)\s+([0][xX][0-9a-fA-F]+)')
        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_514.__name__)
            return False
        params = dict(params)

        unicast_addr = int(params.get('address'), 16)

        btp.mesh_cfg_lpn_polltimeout_get(stack.mesh.net_idx, stack.mesh.address_lt1, unicast_addr)

        return True

    else:
        return False


def hdl_wid_515(params: WIDParams):
    """
    Implements:
    description:
    """
    stack = get_stack()

    if not stack.mesh.iut_is_provisioner:
        return True

    if "Model App Bind" in params.description or r"Model App Unbind" in params.description:
        pattern = re.compile(r'(Element\sAddress|AppKey\sIndex|SIG\sModel\sID)\s=\s+([0-9a-fA-F]+)')
        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_515.__name__)
            return False
        params = dict(params)

        el_address = int(params.get('Element Address'), 16)
        mod_app_idx = int(params.get('AppKey Index'), 16)
        model_id = int(params.get('SIG Model ID'), 16)

        return stack.mesh.model_data == [el_address, mod_app_idx, model_id]

    if "SIG Model App Get" in params.description:
        pattern = re.compile(r'(Element\sAddress|SIG\sModel\sID)\s=\s+([0-9a-fA-F]+)')
        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_515.__name__)
            return False
        params = dict(params)

        el_address = int(params.get('Element Address'))
        model_id = int(params.get('SIG Model ID'))

        return stack.mesh.model_data == [el_address, model_id]

    if "AppKey Add" in params.description:
        pattern = re.compile(r'(NetKeyIndex|AppKeyIndex|AppKey)\s=\s+([0-9a-fA-F]+)')
        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_515.__name__)
            return False
        params = dict(params)

        net_key_idx = int(params.get('NetKeyIndex'), 16)
        app_key_idx = int(params.get('AppKeyIndex'), 16)
        app_key = hex(int(params.get('AppKey'), 16))

        return [net_key_idx, app_key_idx, app_key] == stack.mesh.model_data

    if "Vendor Model App Get" in params.description:
        pattern = re.compile(r'(Element\sAddress|Vendor\sModel\sID)\s=\s+([0-9a-fA-F]+)')
        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_515.__name__)
            return False
        params = dict(params)

        el_addr = int(params.get('Element Address'))
        cid = int(params.get('Vendor Model ID')[4:], 16)
        model_id = int(params.get('Vendor Model ID')[:4], 16)

        return [el_addr, model_id, cid] == stack.mesh.model_data

    if "AppKey Update" in params.description:
        pattern = re.compile(r'(NetKeyIndex|AppKeyIndex|AppKey)\s=\s+([0-9a-fA-F]+)')
        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_515.__name__)
            return False
        params = dict(params)

        net_key_index = int(params.get('NetKeyIndex'))
        app_key_idx = int(params.get('AppKeyIndex'), 16)
        app_key_up = int(params.get('AppKey'), 16)

        return [net_key_index, app_key_idx, app_key_up] == stack.mesh.model_data


def confirm_cfg_model_subscription_add(params):
    model_id = params['Model Identifier']
    el_address = params['ElementAddress']
    sub_address = params['Address']

    stack = get_stack()

    return stack.mesh.model_data == [el_address, sub_address, model_id]


def confirm_cfg_model_subscription_del(params):
    model_id = params['Model Identifier']
    el_address = params['ElementAddress']
    sub_address = params['Address']

    stack = get_stack()

    return stack.mesh.model_data == [el_address, sub_address, model_id]


def confirm_cfg_model_subscription_overwrite(params):
    model_id = params['Model Identifier']
    el_address = params['ElementAddress']
    sub_address = params['Address']

    stack = get_stack()

    return stack.mesh.model_data == [el_address, sub_address, model_id]


def confirm_cfg_model_subscription_del_all(params):
    model_id = params['Model Identifier']
    el_address = params['ElementAddress']

    stack = get_stack()

    return stack.mesh.model_data == [el_address, model_id]


def confirm_cfg_model_subscription_get(params):
    model_id = params['SIG Model Identifier']
    el_address = params['ElementAddress']

    stack = get_stack()

    return stack.mesh.model_data == [el_address, model_id]


def confirm_cfg_model_subscription_va_add(params):
    model_id = params['Model Identifier']
    el_address = params['ElementAddress']
    address_uuid = params['AddressUUID']

    stack = get_stack()

    return stack.mesh.model_data == [el_address, address_uuid, model_id]


def confirm_cfg_model_subscription_va_del(params):
    model_id = params['Model Identifier']
    el_address = params['ElementAddress']
    address_uuid = params['AddressUUID']

    stack = get_stack()

    return stack.mesh.model_data == [el_address, address_uuid, model_id]


def confirm_cfg_model_subscription_va_ovw(params):
    model_id = params['Model Identifier']
    el_address = params['ElementAddress']
    address_uuid = params['AddressUUID']

    stack = get_stack()

    return stack.mesh.model_data == [el_address, address_uuid, model_id]


def confirm_cfg_model_subscription_get_vnd(params):
    el_address = params['ElementAddress']
    vnd_model_id = int(params.get('Vendor Model Identifier'))

    stack = get_stack()

    return stack.mesh.model_data == [el_address, vnd_model_id]


def parse_send(params):
    opcode = params['Op Code']
    cmds = {
        0x801B: confirm_cfg_model_subscription_add,
        0x801C: confirm_cfg_model_subscription_del,
        0x801E: confirm_cfg_model_subscription_overwrite,
        0x801D: confirm_cfg_model_subscription_del_all,
        0x8029: confirm_cfg_model_subscription_get,
        0x8020: confirm_cfg_model_subscription_va_add,
        0x8021: confirm_cfg_model_subscription_va_del,
        0x8022: confirm_cfg_model_subscription_va_ovw,
        0x802B: confirm_cfg_model_subscription_get_vnd,
    }

    if opcode not in cmds:
        return False

    return cmds[opcode](params)


def hdl_wid_518(params: WIDParams):
    """
    Implements:
    description: Please send AppKey Add.
    """
    stack = get_stack()

    if not stack.mesh.iut_is_provisioner:
        return True

    app_key = '0123456789abcdef0123456789fedcba'
    app_key_idx = 0x0000

    if len(stack.mesh.nodes_expected.data) == 2:
        if bool('LT2' in params.test_case_name):
            btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_lt2, stack.mesh.net_key_index, app_key,
                                    app_key_idx)
        else:
            btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index, app_key,
                                    app_key_idx)
    else:
        btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_iut, stack.mesh.net_key_index, app_key,
                                app_key_idx)
        if stack.mesh.status != 0x00:
            return False

        btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index, app_key,
                                app_key_idx)

    return stack.mesh.status == 0x00


def hdl_wid_519(_: WIDParams):
    """
    Implements: CONFIRM_DEVICE_RESET
    description: Click OK to put the IUT back into an unprovisioned state.
    """

    btp.mesh_reset()
    return True


def hdl_wid_520(_: WIDParams):
    """
    Implements: NODE_IDENTITY_START_AD
    description: Please configure the IUT to start advertising on all networks.
    """

    btp.mesh_proxy_identity()
    return True


def hdl_wid_521(_: WIDParams):
    """
    Implements: NODE_IDENTITY_STOP_AD
    description: Please configure the IUT to stop advertising on all networks.
    """

    time.sleep(60)
    return True


def hdl_wid_527(_: WIDParams):
    """
    Implements:
    description: Please click Yes if TSPX_iut_model_id_used supports periodic publishing.
    """
    return True


def hdl_wid_528(_: WIDParams):
    """
    Implements:
    description: Please click Yes if Please click Yes if TSPX_iut_model_id_used supports publishing on state change.
    """
    return True


def hdl_wid_529(_: WIDParams):
    """
    Implements:
    description: Please trigger state change that will generate publish message.
    """
    return True


def hdl_wid_526(params: WIDParams):
    return True


def hdl_wid_560(_: WIDParams):
    """
    Implements:
    description: Lower Tester 2 is waiting for IUT's heartbeat triggered by friendship termination.
    """
    stack = get_stack()
    return stack.mesh.wait_for_lpn_terminated(timeout=60)


def hdl_wid_561(_: WIDParams):
    """
    Implements:
    description: Lower Tester 2 is waiting for IUT's heartbeat triggered by friendship establishment.
    """
    stack = get_stack()
    return stack.mesh.wait_for_lpn_established(timeout=60)


def hdl_wid_562(_: WIDParams):
    """
    Implements:
    description: Friendship will be terminated between Lower Tester 1 and IUT.
                 Verifying no heartbeat is triggered by the termination...
    """
    return True


def hdl_wid_600(_: WIDParams):
    """
    Implements: CONFIGURE_FAULT_ARRAY
    description: Please generate faults on the IUT.
    """
    stack = get_stack()

    test_id, cur_faults, reg_faults = btp.mesh_health_generate_faults()

    stack.mesh.health_test_id.data = test_id
    stack.mesh.health_current_faults.data = cur_faults
    stack.mesh.health_registered_faults.data = reg_faults
    return True


def hdl_wid_601(params: WIDParams):
    """
    Implements: CONFIRM_HEALTH_CURRENT_STATUS
    description: Please confirm the fault array = %s.
    """
    stack = get_stack()

    # This pattern is matching fault array
    pattern = re.compile(r'array\s=\s([0-9a-fA-F]+)')
    params = pattern.findall(params.description)
    if not params:
        logging.error("%s parsing error", hdl_wid_601.__name__)
        return False

    current_faults = stack.mesh.health_current_faults.data.decode('UTF-8')

    if params[0].upper() != current_faults.upper():
        logging.error("Fault array does not match %r vs %r", params[0],
                      current_faults)
        return False
    return True


def hdl_wid_603(params: WIDParams):
    """
    Implements: CONFIRM_HEALTH_FAULT_STATUS_STATUS_1
    description: Please confirm the test ID %x and no registered faults.
    """
    stack = get_stack()

    # Pattern looking for test ID
    pattern = re.compile(r"(ID)\s+([0-9a-fA-F]+)", re.IGNORECASE)
    found = pattern.findall(params.description)
    if not found:
        logging.error("%s Parsing error!", hdl_wid_603.__name__)
        return False

    found = dict(found)

    # Fail if test ID does not match or IUT has faults
    if int(stack.mesh.health_test_id.data) != int(found.get('ID')) or \
            stack.mesh.health_registered_faults.data:
        return False
    return True


def hdl_wid_605(params: WIDParams):
    """
    Implements:
    description:
    """
    stack = get_stack()

    if "Health Fault Get" in params.description:
        pattern = re.compile(r'(Company\sID)\s=\s+([0][xX][0-9a-fA-F]+)')
        command_params = pattern.findall(params.description)

        if not command_params:
            logging.error("%s parsing error", hdl_wid_605.__name__)
            return False
        command_params = dict(command_params)

        cid = int(command_params.get('Company ID'), 16)

        btp.mesh_health_fault_get(stack.mesh.address_lt1, stack.mesh.app_idx, cid)
        return True

    if "Health Fault Clear" in params.description:
        pattern = re.compile(r'(Company\sID)\s=\s+([0][xX][0-9a-fA-F]+)')
        command_params = pattern.findall(params.description)

        if not command_params:
            logging.error("%s parsing error", hdl_wid_605.__name__)
            return False
        command_params = dict(command_params)

        cid = int(command_params.get('Company ID'), 16)
        ack = True

        if "Unreliable" in params.description:
            ack = False

        btp.mesh_health_fault_clear(stack.mesh.address_lt1, stack.mesh.app_idx, cid, ack)

        return (not ack) or (ack and stack.mesh.model_data == 0x00)

    if "Health Fault Test" in params.description:
        pattern = re.compile(r'(Test\sID|Company\sID)\s=\s+([0][xX][0-9a-fA-F]+)')
        command_params = pattern.findall(params.description)

        if not command_params:
            logging.error("%s parsing error", hdl_wid_605.__name__)
            return False
        command_params = dict(command_params)

        cid = int(command_params.get('Company ID'), 16)

        pattern = re.compile(r'(Test\sID|Company\sID)\s=\s+([0-9a-fA-F]+)')
        command_params = pattern.findall(params.description)

        if not command_params:
            logging.error("%s parsing error", hdl_wid_605.__name__)
            return False
        command_params = dict(command_params)

        test_id = int(command_params.get("Test ID"))

        ack = True
        if "Unreliable" in params.description:
            ack = False

        btp.mesh_health_fault_test(stack.mesh.address_lt1, stack.mesh.app_idx, cid, test_id, ack)

        return (not ack) or (ack and stack.mesh.model_data == [test_id, cid])

    if "Health Period Get" in params.description:
        btp.mesh_health_period_get(stack.mesh.address_lt1, stack.mesh.app_idx)
        return True

    if "Health Period Set" in params.description:
        devisor = 0x01
        ack = True

        if "Unreliable" in params.description:
            ack = False

        btp.mesh_health_period_set(stack.mesh.address_lt1, stack.mesh.app_idx, devisor, ack)

        return (not ack) or (ack and stack.mesh.model_data == devisor)

    if "Attention Get" in params.description:
        btp.mesh_health_attention_get(stack.mesh.address_lt1, stack.mesh.app_idx)
        return True

    if "Attention Set" in params.description:
        attention = 0x01
        ack = True

        if "Unreliable" in params.description:
            ack = False

        btp.mesh_health_attention_set(stack.mesh.address_lt1, stack.mesh.app_idx, attention, ack)
        return True


def hdl_wid_606(_: WIDParams):
    """
    Implements:
    description:
    """
    stack = get_stack()

    return stack.mesh.model_data == 1


def hdl_wid_650(params: WIDParams):
    """
    Implements:
    description:
    """
    stack = get_stack()

    if not stack.mesh.iut_is_provisioner:
        return True

    if "Config Relay Get" in params.description:
        btp.mesh_cfg_relay_get(stack.mesh.net_idx, stack.mesh.address_lt1)
        return True

    if "Config Relay Set" in params.description:
        new_relay = 0x00
        new_transmit = 0x00
        btp.mesh_cfg_relay_set(stack.mesh.net_idx, stack.mesh.address_lt1, new_relay, new_transmit)
        return True

    if "Config Model Publication GET" in params.description:
        pattern = re.compile(r'(Element\sAddress|Model\sId)\s=\s+([0][xX][0-9a-fA-F]+)')
        command_params = pattern.findall(params.description)

        if not command_params:
            logging.error("%s parsing error", hdl_wid_650.__name__)
            return False
        command_params = dict(command_params)

        el_address = int(command_params.get('Element Address'), 16)
        model_id = int(command_params.get('Model Id'), 16)

        btp.mesh_cfg_model_publication_get(stack.mesh.net_idx, stack.mesh.address_lt1, el_address, model_id)
        return stack.mesh.status == 0x00

    if "Config Model Publication SET" in params.description:
        pattern = re.compile(r'(Element\sAddress|Publish\sAddress|AppKey\sIndex'
                             r'|Credential\sFlag|RFU|Publish\sTTL|Publish\sPeriod|'
                             r'ModelId)\s=\s+([0-9a-fA-F]+)')

        command_params = pattern.findall(params.description)

        if not command_params:
            logging.error("%s parsing error", hdl_wid_650.__name__)
            return False
        command_params = dict(command_params)

        el_address = int(command_params.get('Element Address'), 16)
        pub_addr = int(command_params.get('Publish Address'), 16)
        appkey_index = int(command_params.get('AppKey Index'), 16)
        cred_flag = int(command_params.get('Credential Flag'), 16)
        ttl = int(command_params.get('Publish TTL'), 16)
        period = int(command_params.get('Publish Period'), 16)
        model_id = int(command_params.get('ModelId'), 16)
        transmit = 0x00

        if "Publish Address = a group address" in params.description:
            pub_addr = 0xC000

        btp.mesh_cfg_model_publication_set(stack.mesh.net_idx, stack.mesh.address_lt1, el_address, model_id, pub_addr,
                                           appkey_index, cred_flag, ttl, period, transmit)
        return stack.mesh.status == 0x00

    if 'Config Model Publication VIRTUAL ADDRESS SET' in params.description:
        pattern = re.compile(
            r'(Element\sAddress|Publish\sAddress|AppKey\sIndex|Credential\sFlag|RFU|Publish\sTTL|Publish\s'
            r'Period|ModelId)\s=\s+([0-9a-fA-F]+)')

        params = pattern.findall(params.description)

        if not params:
            logging.error("%s parsing error", hdl_wid_650.__name__)
            return False
        params = dict(params)

        el_address = int(params.get('Element Address'), 16)
        appkey_index = int(params.get('AppKey Index'), 16)
        cred_flag = int(params.get('Credential Flag'), 16)
        ttl = int(params.get('Publish TTL'), 16)
        period = int(params.get('Publish Period'), 16)
        model_id = int(params.get('ModelId'), 16)
        transmit = 0x00
        app_key = '0123456789abcdef0123456789fedcba'

        btp.mesh_cfg_appkey_add(stack.mesh.net_idx, stack.mesh.address_lt1, stack.mesh.net_key_index, app_key,
                                appkey_index)
        btp.mesh_cfg_model_app_bind(stack.mesh.net_idx, stack.mesh.address_lt1, el_address, appkey_index, model_id)

        btp.mesh_cfg_model_pub_va_set(stack.mesh.net_idx, stack.mesh.address_lt1, el_address,
                                      model_id, stack.mesh.dev_uuid, appkey_index, cred_flag, ttl, period, transmit)
        logging.debug("Status = 0x%2x", stack.mesh.status)
        return stack.mesh.status == 0x00

    if "NetKey Add" in params.description:
        net_key_idx = 0x0001
        net_key = '00000000000000000000000000000001'

        btp.mesh_cfg_netkey_add(stack.mesh.net_idx, stack.mesh.address_lt1, net_key, net_key_idx)

        return stack.mesh.status == 0x00

    if "NetKey Update" in params.description:
        net_key = '00000000000000000000000000000001'

        btp.mesh_cfg_netkey_update(stack.mesh.net_idx, stack.mesh.address_lt1, net_key, stack.mesh.net_key_index)

        return stack.mesh.status == 0x00

    if "NetKey Get" in params.description:
        net_key_idx = 0x0001
        btp.mesh_cfg_netkey_get(stack.mesh.net_idx, stack.mesh.address_lt1, net_key_idx)

        return True

    if "NetKey Delete" in params.description:
        pattern = re.compile(r'index\s+([0-9a-fA-F]+)')
        val = pattern.findall(params.description)
        if not val:
            logging.error("%s parsing error", hdl_wid_650.__name__)
            return False
        net_key_idx = int(val[0], 16)
        btp.mesh_cfg_netkey_del(stack.mesh.net_idx, stack.mesh.address_lt1, net_key_idx)

        return stack.mesh.status == 0x00

    if "Node Reset" in params.description:
        btp.mesh_cfg_node_reset(stack.mesh.net_idx, stack.mesh.address_lt1)

        return stack.mesh.status == 0x01


def hdl_wid_661(params: WIDParams):
    """
    Implements:
    Description: Please reset the IUT. Click OK when IUT is powered up after reset.
    """

    stack = get_stack()

    if not stack.mesh.is_initialized:
        btp.mesh_config_prov()
        btp.mesh_start()

    zephyrctl = btp.get_iut_method()

    zephyrctl.wait_iut_ready_event()
    btp.core_reg_svc_gap()
    btp.core_reg_svc_mesh()
    btp.mesh_init()
    btp.gap_read_controller_info()

    btp.mesh_start()

    return True


def hdl_wid_672(_: WIDParams):
    """
    Please power reset the IUT. Click OK when IUT is powered up.
    """

    stack = get_stack()

    if not stack.mesh.is_initialized:
        btp.mesh_config_prov()
        btp.mesh_start()

    zephyrctl = btp.get_iut_method()

    zephyrctl.wait_iut_ready_event()
    btp.core_reg_svc_gap()
    btp.core_reg_svc_mesh()
    btp.mesh_init()
    btp.gap_read_controller_info()

    btp.mesh_start()

    return True


def hdl_wid_652(_: WIDParams):
    """
    Implements: CONFIRM_GENERIC
    description: Please confirm the %s = %s.
    """

    # TODO: Confirm composition data
    return True


def hdl_wid_674(_: WIDParams):
    return False


def hdl_wid_712(desc):
    """
    Implements:
    description:Please start another PTS and run Lower Tester 2 test case,
    which is the remote unprovisioned device.

    Please set the TSPX_device_uuid2 value to match the
    TSPX_device_uuid1 of Lower Tester 2.

    Click OK, when ready to proceed.
    """
    return True


def hdl_wid_713(_: WIDParams):
    """
    description: Please instruct Lower Tester 2 to advertise with
    Mesh Beacon packet. Then, click OK to continue.
    """
    return True


def hdl_wid_714(desc):
    """
    When Lower Tester 1 instructs to do so,
    click OK to advertise with Mesh Beacon packet.
    """
    return True


def hdl_wid_715(desc):
    """
    Please reset the IUT to the Idle state. Then, click OK to continue.
    """
    zephyrctl = btp.get_iut_method()

    zephyrctl.wait_iut_ready_event()
    btp.core_reg_svc_gap()
    btp.core_reg_svc_mesh()
    btp.mesh_init()
    btp.gap_read_controller_info()
    return True


def hdl_wid_881(params: WIDParams):
    """
    Implements:
    description: Please order IUT to begin advertising with Private Node Identity.
    """
    btp.mesh_proxy_private_identity(True)
    return True


def hdl_wid_882(params: WIDParams):
    """
    Implements:
    description: Please order IUT to stop advertising with Private Node Identity, then click OK.
    """
    btp.mesh_proxy_private_identity(False)
    return True


def hdl_wid_891(params: WIDParams):
    """
    Implements:
    description: Click OK when IUT is sending beacon secured using the new key with Key Refresh Flag (Flags bit 0)
                 set to 0 and the IV Update Flag (Flags bit 1) set to 0.
    """
    return True


def hdl_wid_926(params: WIDParams):
    """
    Implements:
    description: Please send BRIDGE_CAPABILITY_GET:

    MeshApplicationData::Network Header
    Network Header:
        NID: <WildCard: Exists>
        IVI: <WildCard: Exists>
        TTL: <WildCard: Exists>
        CTL: <WildCard: Exists>
        SEQ: <WildCard: Exists>
        SRC: [0x0002]
        DST: [0x0001]
        TransportPDU: <WildCard: Exists>
    MeshApplicationData::Application Data
    Subnet Bridge Server:
        Op Code: [0x80BB] BRIDGING_TABLE_SIZE_GET
        style: MMI_Style_Ok_Cancel2 0x11141
    """
    _, dst = find_src_dst(params.description)

    btp.mesh_bridge_capability_get(dst)
    return True


def hdl_wid_946(_: WIDParams):
    stack = get_stack()

    # TODO: Set IUT to provisioner for client test?

    btp.mesh_cfg_model_app_bind(
        stack.mesh.net_idx, 2, 2, stack.mesh.app_idx, 0x0011)

    btp.mesh_opcodes_aggregator_init(
        stack.mesh.net_idx, stack.mesh.app_idx, stack.mesh.address_lt1, stack.mesh.address_lt1)

    btp.mesh_health_attention_set(stack.mesh.address_lt1, stack.mesh.app_idx, 0x05, True)
    btp.mesh_health_attention_set(stack.mesh.address_lt1, stack.mesh.app_idx, 0x06, False)

    btp.mesh_opcodes_aggregator_send()

    return True


def hdl_wid_950(_: WIDParams):
    return True


def hdl_wid_951(_: WIDParams):
    return True


def hdl_wid_952(params: WIDParams):
    stack = get_stack()

    found = re.findall(r'0x[0-9A-F]+', params.description, re.I)
    if not found:
        logging.error("%s Parsing error!", hdl_wid_952.__name__)
        return False

    page, offset = int(found[0], 16), int(found[1], 16)

    btp.mesh_large_comp_data_get(
        stack.mesh.net_key_idx, stack.mesh.lt1_addr, page, offset)

    return True


def hdl_wid_954(_: WIDParams):
    """
    Implements:
    description: Please send SOLICITATION_PDU_RPL_ITEM_CLEAR.
    """
    stack = get_stack()

    btp.mesh_srpl_clear(stack.mesh.lt1_addr, 1, 5, 1)
    return True


def hdl_wid_955(_: WIDParams):

    """
    Implements:
    description: Please send SOLICITATION_PDU_RPL_ITEM_CLEAR_UNACKNOWLEDGED.
    """
    stack = get_stack()

    btp.mesh_srpl_clear(stack.mesh.lt1_addr, 1, 5, 0)
    return True
