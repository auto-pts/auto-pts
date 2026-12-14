#
# auto-pts - The Bluetooth PTS Automation Framework
#
# Copyright (c) 2017, Intel Corporation.
# Copyright (c) 2024, Codecoup.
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

import re


class TBSBearer:
    """AutoPTS-side tracking of one TBS/GTBS bearer instance's state.

    This only reflects what AutoPTS itself has set (or read back) for the bearer; it cannot see a
    value the IUT may have changed on its own, so any check against it is best effort.

    Attributes:
        inst_index (int)      - TBS bearer instance index, as used by the other TBS BTP commands
                                (e.g. 0xFF for GTBS, see doc/btp_tbs.txt).
        uri_scheme_list (str) - Comma-separated list of URI schemes currently supported by this
                                bearer, exactly as given (schemes are matched case-insensitively,
                                but the original casing is kept in case it is ever needed verbatim).
    """

    def __init__(self, inst_index: int, uri_scheme_list: str):
        """
        Params:
            inst_index (int)      - See the inst_index attribute.
            uri_scheme_list (str) - Initial value for the uri_scheme_list attribute.
        """

        self.inst_index = inst_index
        # Set through set_uri_scheme_list(), rather than assigned directly, so construction goes
        # through the same validation as any later update.
        self.uri_scheme_list: str = ''
        self.set_uri_scheme_list(uri_scheme_list)

    @classmethod
    def _validate_uri_scheme(cls, uri_scheme: str) -> None:
        """Raise ValueError if uri_scheme is not a valid URI scheme name.

        Params:
            uri_scheme (str) - URI scheme name to validate, e.g. 'tel'.
        """

        # RFC 3986 section 3.1 defines the syntax of a scheme name as
        # scheme = ALPHA *( ALPHA / DIGIT / "+" / "-" / "." ). Schemes are case-insensitive, though
        # RFC 7595 (URI scheme registration procedures) recommends lowercase as the canonical form
        # for newly registered/documented ones. Both cases are accepted here; comparisons are
        # always case-insensitive (see supports_scheme()).
        uri_scheme_re = re.compile(r'[A-Za-z][A-Za-z0-9+.-]*')

        if not uri_scheme_re.fullmatch(uri_scheme):
            raise ValueError(f'{uri_scheme!r} is not a valid URI scheme name')

    @classmethod
    def _validate_uri_scheme_list(cls, uri_scheme_list: str) -> None:
        """Raise ValueError if uri_scheme_list is not a comma-separated list of valid, unique
        (case-insensitively) URI scheme names.

        Params:
            uri_scheme_list (str) - Comma-separated list of URI scheme names to validate.
        """

        schemes = uri_scheme_list.split(',')
        for uri_scheme in schemes:
            cls._validate_uri_scheme(uri_scheme)

        lowercase_schemes = [scheme.lower() for scheme in schemes]
        if len(lowercase_schemes) != len(set(lowercase_schemes)):
            raise ValueError(f'{uri_scheme_list!r} contains duplicate URI schemes')

    def set_uri_scheme_list(self, uri_scheme_list: str) -> None:
        """Record the URI schemes currently supported by this bearer.

        Params:
            uri_scheme_list (str) - Comma-separated list of URI schemes now supported by this bearer.
        """

        self._validate_uri_scheme_list(uri_scheme_list)
        self.uri_scheme_list = uri_scheme_list

    def supports_scheme(self, uri_scheme: str) -> bool:
        """Return whether this bearer currently supports the given URI scheme (case-insensitively).

        Params:
            uri_scheme (str) - URI scheme name to check, e.g. 'tel'.
        """

        self._validate_uri_scheme(uri_scheme)
        supported_schemes = (scheme.lower() for scheme in self.uri_scheme_list.split(','))
        return uri_scheme.lower() in supported_schemes

    def get_unused_uri_scheme(self) -> str:
        """Return a recognized URI scheme not yet supported by this bearer."""

        # Pool of URI schemes to pick an unused one from. PTS validates each scheme in the Bearer URI
        # Schemes Supported List against a set of recognized names (TBS spec 3.4 gives "tel,sip,skype"
        # as an example value). The full registry of URI schemes is at
        # https://www.iana.org/assignments/uri-schemes; this is just a convenient subset, not meant
        # to be exhaustive. 'tel' and 'skype' are the ones bearers are set up with initially, kept
        # here so they are still candidates if ever freed up.
        candidate_uri_schemes = (
            'http', 'https', 'ftp', 'ftps', 'mailto', 'sip', 'sips', 'urn', 'ws', 'wss', 'file',
            'data', 'tel', 'skype',
        )

        for scheme in candidate_uri_schemes:
            if not self.supports_scheme(scheme):
                return scheme

        raise RuntimeError('No unused URI scheme left in the candidate pool')


class TBS:
    # Instance index reserved for the GTBS bearer; at most one may ever be registered. Plain TBS
    # bearers are assigned sequential indices starting at 0x00 as they are registered. See the note
    # at the top of doc/btp_tbs.txt for the full definition.
    GTBS_INST_INDEX = 0xFF

    def __init__(self):
        self.event_queues = {}
        # inst_index (int) -> TBSBearer, for every bearer AutoPTS has registered
        self.bearers: dict[int, TBSBearer] = {}
        self._next_tbs_inst_index = 0

    def event_received(self, event_type, event_data_tuple):
        self.event_queues[event_type].append(event_data_tuple)

    def get_bearer(self, inst_index: int) -> TBSBearer:
        """Return the TBSBearer registered at inst_index, raising KeyError if there is none.

        Params:
            inst_index (int) - Instance index of a bearer previously passed to register_bearer().
        """

        if inst_index not in self.bearers:
            raise KeyError(f'No TBS bearer registered at index {inst_index}')

        return self.bearers[inst_index]

    def register_bearer(self, gtbs: bool, uri_scheme_list: str) -> int:
        """Track a newly registered bearer and return the instance index assigned to it.

        Params:
            gtbs (bool)            - True to register the (single) GTBS bearer; False for a plain
                                     TBS bearer, which gets the next unused index starting at 0x00.
            uri_scheme_list (str)  - Comma-separated list of URI schemes the bearer supports initially.

        Returns:
            The instance index the other TBS BTP commands must use to address this bearer.
        """

        if gtbs:
            inst_index = self.GTBS_INST_INDEX
            if inst_index in self.bearers:
                raise ValueError('The GTBS bearer is already registered')
        else:
            inst_index = self._next_tbs_inst_index
            self._next_tbs_inst_index += 1

        self.bearers[inst_index] = TBSBearer(inst_index, uri_scheme_list)
        return inst_index

    def get_unused_uri_scheme(self) -> str:
        """Return a recognized URI scheme not yet supported by any known bearer.

        This is a workaround for IUTs whose characteristic value combines more than one bearer's
        schemes: reusing a scheme already supported by any of them might not change anything
        observable for such an IUT, so picking one unused by any of them guarantees the
        characteristic value changes everywhere. To check only one specific bearer instead, use
        get_bearer(inst_index).get_unused_uri_scheme().
        """

        # See TBSBearer.get_unused_uri_scheme() for why these specific names were picked.
        candidate_uri_schemes = (
            'http', 'https', 'ftp', 'ftps', 'mailto', 'sip', 'sips', 'urn', 'ws', 'wss', 'file',
            'data', 'tel', 'skype',
        )

        for scheme in candidate_uri_schemes:
            if not any(bearer.supports_scheme(scheme) for bearer in self.bearers.values()):
                return scheme

        raise RuntimeError('No unused URI scheme left in the candidate pool')
