"""Inert reference for the proposed catalogue and share boundary in #96.

All identities, labels, revisions and artifact references are invented here.
No product module, filesystem, Git, Home contents, credentials, agents or
network are used. Fixture-host methods receive already-verified synthetic
identities; they are not authentication or authorization APIs for real users.
The model has no persistence or service requirement and grants no execution,
edit, export, launch, or actual artifact access.
"""

from dataclasses import asdict, dataclass
from enum import Enum
import unittest


@dataclass(frozen=True)
class TeamId:
    value: int


@dataclass(frozen=True)
class WorkspaceId:
    value: int


@dataclass(frozen=True)
class HomeId:
    value: int


@dataclass(frozen=True)
class AgentId:
    value: int


@dataclass(frozen=True)
class ActorId:
    value: int


@dataclass(frozen=True)
class ArtifactId:
    value: int


@dataclass(frozen=True)
class ShareId:
    value: int


@dataclass(frozen=True)
class Space:
    team: TeamId
    workspace: WorkspaceId


@dataclass(frozen=True)
class HomeKey:
    space: Space
    home: HomeId


@dataclass(frozen=True)
class Audience:
    space: Space
    reader: ActorId


@dataclass(frozen=True)
class OperatorBinding:
    # Fixture-host verified operator in this exact space, not a numeric
    # actor ID copied from another team's namespace.
    space: Space
    actor: ActorId


class Label(Enum):
    REPEATED_FIXTURE = "shared-fixture"


@dataclass(frozen=True)
class MetadataPreview:
    # Exact allowlist, selected by fixture setup, not derived from Home files.
    home_ref: HomeId
    workspace_ref: WorkspaceId
    agent_ref: AgentId
    label: str
    metadata_generation: int


@dataclass(frozen=True)
class HomeRecord:
    agent: AgentId
    label: Label
    owner: OperatorBinding
    generation: int


@dataclass(frozen=True)
class MetadataGrant:
    revision: int
    generation: int
    active: bool


@dataclass(frozen=True)
class MetadataScope:
    origin: object
    key: HomeKey
    reader: ActorId
    grant: MetadataGrant


@dataclass(frozen=True)
class ArtifactKey:
    home: HomeKey
    artifact: ArtifactId


@dataclass(frozen=True)
class SharePreview:
    # A fixture-host correlation, not a public catalogue field or content.
    origin: object
    key: ArtifactKey
    home_generation: int
    source_revision: int
    audience: Audience


class Decision(Enum):
    APPROVE_REFERENCE = "approve-reference"
    DECLINE = "decline"


@dataclass(frozen=True)
class Approval:
    key: ArtifactKey
    home_generation: int
    source_revision: int
    audience: Audience
    revision: int
    active: bool


@dataclass(frozen=True)
class ShareScope:
    origin: object
    share: ShareId
    audience: Audience
    approval_revision: int


@dataclass(frozen=True)
class SharedReference:
    # The deliberately selected synthetic reference only; no contents, paths,
    # Git history/hash, native data, provider or external credential references.
    share_ref: ShareId
    artifact_ref: ArtifactId
    source_revision: int


class Refused(Exception):
    pass


class Catalogue:
    def __init__(self, homes, revisions):
        self._origin = object()
        self.homes = dict(homes)
        # Synthetic source counters, not Git IDs or file fingerprints.
        self.revisions = dict(revisions)
        self.grants = {}
        self.approvals = {}

    def grant_metadata(self, key, reader, expected_revision, *, active):
        # Fixture-host-only decisions; no team membership implies this grant.
        home = self.homes[key]
        previous = self.grants.get((key, reader))
        revision = previous.revision if previous else None
        if revision != expected_revision:
            raise Refused
        current = MetadataGrant((revision or 0) + 1, home.generation, active)
        self.grants[(key, reader)] = current
        return current.revision

    def admit_metadata(self, key, audience):
        if not isinstance(audience, Audience) or audience.space != key.space:
            raise Refused
        reader = audience.reader
        grant = self.grants.get((key, reader))
        home = self.homes.get(key)
        if not home or not grant or not grant.active or grant.generation != home.generation:
            raise Refused
        return MetadataScope(self._origin, key, reader, grant)

    def _check_metadata(self, scope):
        if not isinstance(scope, MetadataScope) or scope.origin is not self._origin:
            raise Refused
        home = self.homes.get(scope.key)
        current = self.grants.get((scope.key, scope.reader))
        if (
            not home
            or current != scope.grant
            or not current.active
            or home.generation != current.generation
        ):
            raise Refused
        return home

    def preview_metadata(self, scope, requested):
        home = self._check_metadata(scope)
        # Foreign and unknown entries are indistinguishable for a valid scope.
        if requested != scope.key:
            return None
        return MetadataPreview(
            scope.key.home,
            scope.key.space.workspace,
            home.agent,
            home.label.value,
            home.generation,
        )

    def list_metadata(self, scope, requested_space):
        # C1 deliberately admits one explicit Home grant, not a global
        # catalogue listing or an implicit enumerable team membership.
        self._check_metadata(scope)
        if requested_space != scope.key.space:
            raise Refused
        return (self.preview_metadata(scope, scope.key),)

    def replace_generation(self, key, owner, expected_generation):
        home = self.homes[key]
        if home.owner != owner or home.generation != expected_generation:
            raise Refused
        self.homes[key] = HomeRecord(home.agent, home.label, home.owner, home.generation + 1)

    def update_source_revision(self, key, owner, expected_revision):
        home = self.homes.get(key.home)
        if not home or home.owner != owner or self.revisions.get(key) != expected_revision:
            raise Refused
        self.revisions[key] = expected_revision + 1

    def preview_share(self, key, owner, audience):
        # An operator decision for one exact synthetic artifact in its own
        # space. A metadata scope alone is not an operator/share decision.
        home = self.homes.get(key.home)
        revision = self.revisions.get(key)
        if not home or home.owner != owner or revision is None or audience.space != key.home.space:
            raise Refused
        return SharePreview(self._origin, key, home.generation, revision, audience)

    def approve_share(self, preview, owner, share, decision):
        # A separate, deliberate fixture-host decision for exactly what was
        # previewed. No implicit approval or silent update to a different
        # source revision, audience, Home generation or catalogue instance.
        if (
            not isinstance(preview, SharePreview)
            or preview.origin is not self._origin
            or decision is not Decision.APPROVE_REFERENCE
            or share in self.approvals
        ):
            raise Refused
        current = self.preview_share(preview.key, owner, preview.audience)
        if current != preview:
            raise Refused
        self.approvals[share] = Approval(
            preview.key,
            preview.home_generation,
            preview.source_revision,
            preview.audience,
            1,
            True,
        )

    def _current_share(self, share, audience):
        approval = self.approvals.get(share)
        if not approval or not approval.active or approval.audience != audience:
            raise Refused
        home = self.homes.get(approval.key.home)
        if (
            not home
            or home.generation != approval.home_generation
            or self.revisions.get(approval.key) != approval.source_revision
        ):
            raise Refused
        return approval

    def admit_share(self, share, audience):
        # Separate fixture-verified intended recipient; not inferred from a
        # metadata grant, team membership, Home name or another share.
        approval = self._current_share(share, audience)
        return ShareScope(self._origin, share, audience, approval.revision)

    def read_share(self, scope, requested):
        if (
            not isinstance(scope, ShareScope)
            or scope.origin is not self._origin
            or scope.share != requested
        ):
            raise Refused
        approval = self._current_share(scope.share, scope.audience)
        if approval.revision != scope.approval_revision:
            raise Refused
        # There is no file, export or artifact payload here: this is only a
        # readback of the inert reference after independent approval.
        return SharedReference(scope.share, approval.key.artifact, approval.source_revision)

    def revoke_share(self, share, owner, expected_revision):
        approval = self.approvals.get(share)
        if (
            not approval
            or not approval.active
            or approval.revision != expected_revision
            or self.homes[approval.key.home].owner != owner
        ):
            raise Refused
        self.approvals[share] = Approval(
            approval.key,
            approval.home_generation,
            approval.source_revision,
            approval.audience,
            approval.revision + 1,
            False,
        )


def fixture():
    a = Space(TeamId(1), WorkspaceId(1))
    b = Space(TeamId(2), WorkspaceId(1))
    a2 = Space(TeamId(1), WorkspaceId(2))
    ha = HomeKey(a, HomeId(1))
    hb = HomeKey(b, HomeId(1))
    ha2 = HomeKey(a2, HomeId(1))
    peer = HomeKey(a, HomeId(2))
    homes = {
        key: HomeRecord(AgentId(1), Label.REPEATED_FIXTURE, OperatorBinding(key.space, ActorId(1)), 1)
        for key in (ha, hb, ha2, peer)
    }
    artifact = ArtifactKey(ha, ArtifactId(1))
    catalog = Catalogue(homes, {artifact: 1, ArtifactKey(hb, ArtifactId(1)): 1})
    catalog.grant_metadata(ha, ActorId(2), None, active=True)
    catalog.grant_metadata(hb, ActorId(2), None, active=True)
    return catalog, ha, hb, ha2, peer, artifact


class TeamMetadataReferenceTests(unittest.TestCase):
    def test_identical_labels_local_ids_and_agent_refs_are_not_authority(self):
        c, a, b, a2, peer, _ = fixture()
        sa = c.admit_metadata(a, Audience(a.space, ActorId(2)))
        sb = c.admit_metadata(b, Audience(b.space, ActorId(2)))
        self.assertEqual(a.home, b.home)
        self.assertEqual(c.homes[a].agent, c.homes[b].agent)
        self.assertEqual(c.homes[a].label, c.homes[b].label)
        expected = MetadataPreview(HomeId(1), WorkspaceId(1), AgentId(1), "shared-fixture", 1)
        self.assertEqual(c.preview_metadata(sa, a), expected)
        self.assertEqual(c.preview_metadata(sb, b), expected)
        self.assertEqual(c.list_metadata(sa, a.space), (expected,))
        with self.assertRaises(Refused):
            c.admit_metadata(b, Audience(a.space, ActorId(2)))
        for foreign in (b, a2, peer, HomeKey(a.space, HomeId(999))):
            self.assertIsNone(c.preview_metadata(sa, foreign))
        for foreign in (b, a2):
            with self.assertRaises(Refused):
                c.list_metadata(sa, foreign.space)
        for foreign in (a2, peer):
            with self.assertRaises(Refused):
                c.admit_metadata(foreign, Audience(foreign.space, ActorId(2)))
        other, same, *_ = fixture()
        with self.assertRaises(Refused):
            other.preview_metadata(sa, same)
        self.assertEqual(other.preview_metadata(other.admit_metadata(same, Audience(same.space, ActorId(2))), same), expected)

    def test_preview_allowlist_revoke_regrant_and_generation_change(self):
        c, a, b, _, _, _ = fixture()
        old = c.admit_metadata(a, Audience(a.space, ActorId(2)))
        independent = c.admit_metadata(b, Audience(b.space, ActorId(2)))
        before = asdict(c.preview_metadata(old, a))
        self.assertEqual(
            set(before),
            {"home_ref", "workspace_ref", "agent_ref", "label", "metadata_generation"},
        )
        self.assertEqual(before["label"], "shared-fixture")
        revoked = c.grant_metadata(a, ActorId(2), 1, active=False)
        with self.assertRaises(Refused):
            c.admit_metadata(a, Audience(a.space, ActorId(2)))
        with self.assertRaises(Refused):
            c.preview_metadata(old, a)
        c.grant_metadata(a, ActorId(2), revoked, active=True)
        fresh = c.admit_metadata(a, Audience(a.space, ActorId(2)))
        with self.assertRaises(Refused):
            c.list_metadata(old, a.space)
        self.assertEqual(asdict(c.preview_metadata(fresh, a)), before)
        c.replace_generation(a, OperatorBinding(a.space, ActorId(1)), 1)
        with self.assertRaises(Refused):
            c.preview_metadata(fresh, a)
        with self.assertRaises(Refused):
            c.admit_metadata(a, Audience(a.space, ActorId(2)))
        c.grant_metadata(a, ActorId(2), 3, active=True)
        replacement = c.admit_metadata(a, Audience(a.space, ActorId(2)))
        self.assertEqual(c.preview_metadata(replacement, a).metadata_generation, 2)
        self.assertEqual(c.preview_metadata(independent, b).metadata_generation, 1)

    def test_share_requires_explicit_exact_revision_and_recipient(self):
        c, a, b, _, _, artifact = fixture()
        reader = ActorId(2)
        viewer = c.admit_metadata(a, Audience(a.space, reader))
        recipient = Audience(a.space, reader)
        owner = OperatorBinding(a.space, ActorId(1))
        wrong_owner = OperatorBinding(b.space, ActorId(1))
        share = ShareId(1)
        with self.assertRaises(Refused):
            c.admit_share(share, recipient)
        with self.assertRaises(Refused):
            c.read_share(viewer, share)
        with self.assertRaises(Refused):
            c.preview_share(artifact, OperatorBinding(a.space, reader), recipient)
        with self.assertRaises(Refused):
            c.preview_share(artifact, wrong_owner, recipient)
        with self.assertRaises(Refused):
            c.preview_share(artifact, owner, Audience(b.space, reader))
        preview = c.preview_share(artifact, owner, recipient)
        with self.assertRaises(Refused):
            c.approve_share(preview, wrong_owner, share, Decision.APPROVE_REFERENCE)
        with self.assertRaises(Refused):
            c.approve_share(preview, owner, share, Decision.DECLINE)
        c.update_source_revision(artifact, owner, 1)
        with self.assertRaises(Refused):
            c.approve_share(preview, owner, share, Decision.APPROVE_REFERENCE)
        self.assertEqual(c.approvals, {})
        fresh = c.preview_share(artifact, owner, recipient)
        c.approve_share(fresh, owner, share, Decision.APPROVE_REFERENCE)
        for unauthorized in (Audience(b.space, reader), Audience(a.space, ActorId(3))):
            with self.assertRaises(Refused):
                c.admit_share(share, unauthorized)
        scope = c.admit_share(share, recipient)
        with self.assertRaises(Refused):
            c.read_share(scope, ShareId(999))
        value = c.read_share(scope, share)
        self.assertEqual(value, SharedReference(share, artifact.artifact, 2))
        self.assertEqual(set(asdict(value)), {"share_ref", "artifact_ref", "source_revision"})
        other, *_ = fixture()
        with self.assertRaises(Refused):
            other.approve_share(fresh, owner, share, Decision.APPROVE_REFERENCE)
        with self.assertRaises(Refused):
            other.read_share(scope, share)

    def test_share_revocation_and_source_change_stop_future_reads_only(self):
        c, a, _, _, _, artifact = fixture()
        recipient = Audience(a.space, ActorId(2))
        owner = OperatorBinding(a.space, ActorId(1))
        share = ShareId(1)
        preview = c.preview_share(artifact, owner, recipient)
        c.approve_share(preview, owner, share, Decision.APPROVE_REFERENCE)
        scope = c.admit_share(share, recipient)
        already_returned = c.read_share(scope, share)
        c.revoke_share(share, owner, 1)
        with self.assertRaises(Refused):
            c.read_share(scope, share)
        with self.assertRaises(Refused):
            c.admit_share(share, recipient)
        # Revocation cannot recall a previously returned copy.
        self.assertEqual(already_returned, SharedReference(share, artifact.artifact, 1))
        second = ShareId(2)
        second_preview = c.preview_share(artifact, owner, recipient)
        c.approve_share(second_preview, owner, second, Decision.APPROVE_REFERENCE)
        current = c.admit_share(second, recipient)
        c.update_source_revision(artifact, owner, 1)
        with self.assertRaises(Refused):
            c.read_share(current, second)
        with self.assertRaises(Refused):
            c.admit_share(second, recipient)
        with self.assertRaises(Refused):
            c.approve_share(preview, owner, ShareId(3), Decision.APPROVE_REFERENCE)
        fresh = c.preview_share(artifact, owner, recipient)
        c.approve_share(fresh, owner, ShareId(3), Decision.APPROVE_REFERENCE)
        third_scope = c.admit_share(ShareId(3), recipient)
        self.assertEqual(
            c.read_share(third_scope, ShareId(3)),
            SharedReference(ShareId(3), artifact.artifact, 2),
        )
        c.replace_generation(a, OperatorBinding(a.space, ActorId(1)), 1)
        with self.assertRaises(Refused):
            c.admit_share(ShareId(3), recipient)
        with self.assertRaises(Refused):
            c.read_share(third_scope, ShareId(3))


if __name__ == "__main__":
    unittest.main()
