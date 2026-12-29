
-- TrustShare: Organization Groups and Secure Sharing
-- Additive migration. Safe to run more than once.
-- Does not delete or modify existing records.

CREATE TABLE IF NOT EXISTS organization_groups (
    id BIGSERIAL PRIMARY KEY,
    organization_id BIGINT NOT NULL
        REFERENCES organizations(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    created_by BIGINT NOT NULL
        REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMP WITHOUT TIME ZONE
        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_org_group_name
        UNIQUE (organization_id, name)
);

CREATE INDEX IF NOT EXISTS ix_organization_groups_org
    ON organization_groups(organization_id);


CREATE TABLE IF NOT EXISTS organization_group_members (
    organization_id BIGINT NOT NULL,
    group_id BIGINT NOT NULL
        REFERENCES organization_groups(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE
        NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (group_id, user_id),
    CONSTRAINT fk_org_group_member_membership
        FOREIGN KEY (organization_id, user_id)
        REFERENCES organization_memberships(organization_id, user_id)
        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS ix_org_group_members_org_user
    ON organization_group_members(organization_id, user_id);


CREATE TABLE IF NOT EXISTS organization_share_targets (
    id BIGSERIAL PRIMARY KEY,
    organization_id BIGINT NOT NULL
        REFERENCES organizations(id) ON DELETE CASCADE,
    share_id BIGINT NOT NULL
        REFERENCES shares(id) ON DELETE CASCADE,
    target_type VARCHAR(10) NOT NULL
        CHECK (target_type IN ('all', 'group', 'user')),
    target_user_id BIGINT
        REFERENCES users(id) ON DELETE CASCADE,
    group_id BIGINT
        REFERENCES organization_groups(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITHOUT TIME ZONE
        NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT ck_org_share_target_shape CHECK (
        (target_type = 'all'
            AND target_user_id IS NULL
            AND group_id IS NULL)
        OR
        (target_type = 'group'
            AND target_user_id IS NULL
            AND group_id IS NOT NULL)
        OR
        (target_type = 'user'
            AND target_user_id IS NOT NULL
            AND group_id IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS ix_org_share_targets_share
    ON organization_share_targets(share_id);

CREATE INDEX IF NOT EXISTS ix_org_share_targets_org
    ON organization_share_targets(organization_id);

CREATE INDEX IF NOT EXISTS ix_org_share_targets_user
    ON organization_share_targets(target_user_id);

CREATE INDEX IF NOT EXISTS ix_org_share_targets_group
    ON organization_share_targets(group_id);
