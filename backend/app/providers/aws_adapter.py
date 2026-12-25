from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.providers.base import CloudProviderAdapter, NormalizedCostItem, VerifyResult

logger = logging.getLogger(__name__)


class AWSReadOnlyAdapter(CloudProviderAdapter):
    """Strictly read-only AWS adapter (STS AssumeRole + External ID or RO IAM key fallback).

    Contains ZERO mutating/write/delete AWS API calls.
    """

    provider = "aws"

    def __init__(
        self,
        *,
        region: str = "us-east-1",
        role_arn: str | None = None,
        external_id: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        session_factory: Any = None,
    ) -> None:
        self.region = region
        self.role_arn = role_arn
        self.external_id = external_id
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self._session_factory = session_factory

    def _build_session(self) -> Any:
        if self._session_factory is not None:
            return self._session_factory()

        if self.role_arn:
            sts = boto3.client("sts", region_name=self.region)
            assume_kwargs: dict[str, Any] = {
                "RoleArn": self.role_arn,
                "RoleSessionName": "cloudguard-readonly-session",
                "DurationSeconds": 900,
            }
            if self.external_id:
                assume_kwargs["ExternalId"] = self.external_id
            creds = sts.assume_role(**assume_kwargs)["Credentials"]
            return boto3.Session(
                aws_access_key_id=creds["AccessKeyId"],
                aws_secret_access_key=creds["SecretAccessKey"],
                aws_session_token=creds["SessionToken"],
                region_name=self.region,
            )

        if self.access_key_id and self.secret_access_key:
            return boto3.Session(
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                region_name=self.region,
            )

        return boto3.Session(region_name=self.region)

    def verify_connection(self) -> VerifyResult:
        try:
            session = self._build_session()
            sts = session.client("sts", region_name=self.region)
            identity = sts.get_caller_identity()

            telemetry_ok = False
            try:
                cw = session.client("cloudwatch", region_name=self.region)
                cw.list_metrics(Namespace="AWS/EC2")
                telemetry_ok = True
            except (ClientError, BotoCoreError):
                telemetry_ok = False

            ce_ok = False
            try:
                ce = session.client("ce", region_name="us-east-1")
                today = date.today()
                ce.get_dimension_values(
                    TimePeriod={
                        "Start": today.replace(day=1).isoformat(),
                        "End": today.isoformat(),
                    },
                    Dimension="SERVICE",
                )
                ce_ok = True
            except (ClientError, BotoCoreError) as exc:
                return VerifyResult(
                    ok=False,
                    read_only_verified=False,
                    has_telemetry_access=telemetry_ok,
                    details={"account": identity.get("Account")},
                    error_message=f"Cost Explorer read denied: {exc}",
                )

            return VerifyResult(
                ok=ce_ok,
                read_only_verified=ce_ok,
                has_telemetry_access=telemetry_ok,
                details={
                    "account": identity.get("Account"),
                    "arn": identity.get("Arn"),
                    "cost_explorer": ce_ok,
                    "cloudwatch": telemetry_ok,
                },
            )
        except (ClientError, BotoCoreError, Exception) as exc:
            logger.warning("AWS read-only verification failed: %s", exc)
            return VerifyResult(
                ok=False,
                read_only_verified=False,
                has_telemetry_access=False,
                error_message=str(exc),
            )

    def fetch_daily_costs(self, start_date: date, end_date: date) -> list[NormalizedCostItem]:
        session = self._build_session()
        ce = session.client("ce", region_name="us-east-1")
        resp = ce.get_cost_and_usage(
            TimePeriod={
                "Start": start_date.isoformat(),
                "End": end_date.isoformat(),
            },
            Granularity="DAILY",
            Metrics=["UnblendedCost", "NetUnblendedCost"],
            GroupBy=[
                {"Type": "DIMENSION", "Key": "SERVICE"},
                {"Type": "DIMENSION", "Key": "REGION"},
            ],
        )
        items: list[NormalizedCostItem] = []
        for bucket in resp.get("ResultsByTime", []):
            usage_d = date.fromisoformat(bucket["TimePeriod"]["Start"])
            for grp in bucket.get("Groups", []):
                keys = grp.get("Keys", ["Unknown", "global"])
                svc = str(keys[0])
                reg = str(keys[1]) if len(keys) > 1 and keys[1] else "global"
                metrics = grp.get("Metrics", {})
                unblended = metrics.get("UnblendedCost", {})
                net_unb = metrics.get("NetUnblendedCost", unblended)
                billed = Decimal(str(unblended.get("Amount", "0")))
                effective = Decimal(str(net_unb.get("Amount", str(billed))))
                if billed == 0 and effective == 0:
                    continue
                items.append(
                    NormalizedCostItem(
                        usage_date=usage_d,
                        provider="aws",
                        service_name=svc[:120],
                        region=reg[:64],
                        billed_cost=billed,
                        effective_cost=effective,
                        currency=str(unblended.get("Unit", "USD"))[:3],
                    )
                )
        return items
