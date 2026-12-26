# Review changes to a local skill

**[Agent Home](../README.md)**  /  [All guides](guide.md)

Use drafts to keep a proposed improvement out of the active skill tree until you review it. This is a local, manual workflow; it does not install a learner, schedule a job, contact Skillstore, or grant the harness new permissions.

## Prepare and review the draft

1. Copy an existing canonical `skills/<name>/SKILL.md` into a private working file outside the tracked Home. Change only the procedure, not its frontmatter. Start with one correction you expect to use again. Keep user facts in separately authorized memory and temporary task state in a handoff.
2. Save the draft with a brief reason that explains what went wrong and what the revised procedure should do differently. Do not include credentials, transcripts, or unrelated personal details.
3. Inspect the exact diff. Test the new instruction against the case that prompted it and a case that should still work. If the active skill changed after the draft was created, make a new draft against the current version rather than forcing an overwrite.
4. When satisfied, apply the exact draft and check the changed skill. Start a fresh harness session before testing native discovery. Review other working-tree changes before committing.

## Apply or undo the exact draft

```sh
soulsteads skill propose helper starter /private/candidate.md \
  --reason 'The handoff omitted verification of the result.'
soulsteads skill show helper DRAFT_ID
soulsteads skill apply helper DRAFT_ID
# Optional: restore just this skill if it still contains the applied bytes.
soulsteads skill undo helper DRAFT_ID
```

## Reject a draft

To decline a draft, run `soulsteads skill reject helper DRAFT_ID` while its base is still active. This deletes the private draft, so that ID can no longer be shown or applied unless someone explicitly proposes the same bytes and reason again. Rejection refuses a changed base, including an applied draft whose saved bytes may still be needed for undo.

## Keep review state private

Drafts are private and Git-ignored. Keep the ID returned by `propose`, which binds the reviewed bytes, target, and reason. Check the private review content from `show` before forwarding it. `apply` is the approval action for that exact draft. `undo` refuses to replace later edits. These commands leave the Git index and history alone. Pause the harness and other editors while applying, rejecting, or undoing a draft. Set native filesystem permissions independently to keep a harness with general write tools within its intended scope.

For a Git record, commit the reviewed change separately. If you later undo it, review and commit the restoration as another change. If the draft is no longer available, Git history still contains any committed version. On a clean Home, `soulsteads revert helper PRIOR_REVISION` restores the **whole tracked snapshot** as a new commit, not just the skill. See [Agent Skillstore](https://github.com/soulsteads/soulsteads-agent-skillstore) for publishing reviewed skill versions across Homes.
