# filename: app/Agents/analyse_code_agent/stages/stage_3_extraction/informatica_parser.py
"""Informatica PowerCenter XML parser."""
from __future__ import annotations

import uuid
from typing import Any

from lxml import etree

from app.Agents.analyse_code_agent.models.ingestion import RoutedFile
from app.Agents.analyse_code_agent.stages.stage_3_extraction.base_parser import BaseParser


class InformaticaParser(BaseParser):
    parser_key = "informatica"

    async def parse(self, routed_file: RoutedFile) -> list[dict[str, Any]]:
        parser = etree.XMLParser(recover=True, resolve_entities=False, load_dtd=False)
        try:
            tree = etree.parse(str(routed_file.file.absolute_path), parser)
        except (OSError, etree.XMLSyntaxError):
            return []

        root = tree.getroot()
        if _tag(root) != "POWERMART":
            return []

        instance_roles = _instance_roles(root)
        extractions: list[dict[str, Any]] = []

        for source in root.iterfind(".//SOURCE"):
            name = source.get("NAME")
            extractions.append(_extraction(
                routed_file,
                "informatica_source",
                "source",
                {
                    "name": name,
                    "database_type": source.get("DATABASETYPE"),
                    "constraint": source.get("CONSTRAINT"),
                    "table_options": source.get("TABLEOPTIONS"),
                    "fields": _fields(source, "SOURCEFIELD"),
                    "flatfile": _child_attributes(source, "FLATFILE"),
                    "attributes": _table_attributes(source),
                },
                sources=[name] if name else [],
                element=source,
            ))

        for target in root.iterfind(".//TARGET"):
            name = target.get("NAME")
            extractions.append(_extraction(
                routed_file,
                "informatica_target",
                "target",
                {
                    "name": name,
                    "database_type": target.get("DATABASETYPE"),
                    "constraint": target.get("CONSTRAINT"),
                    "table_options": target.get("TABLEOPTIONS"),
                    "fields": _fields(target, "TARGETFIELD"),
                    "flatfile": _child_attributes(target, "FLATFILE"),
                    "attributes": _table_attributes(target),
                },
                targets=[name] if name else [],
                element=target,
            ))

        for transformation in root.iterfind(".//TRANSFORMATION"):
            name = transformation.get("NAME")
            transform_type = transformation.get("TYPE")
            extractions.append(_extraction(
                routed_file,
                "informatica_transformation",
                "transformation",
                {
                    "name": name,
                    "operation": transform_type,
                    "fields": _fields(transformation, "TRANSFORMFIELD"),
                    "groups": _groups(transformation),
                    "attributes": _table_attributes(transformation),
                },
                element=transformation,
            ))

        for workflow in root.iterfind(".//WORKFLOW"):
            extractions.append(_extraction(
                routed_file,
                "informatica_workflow",
                "execution_metadata",
                {
                    "name": workflow.get("NAME"),
                    "is_enabled": workflow.get("ISENABLED"),
                    "is_valid": workflow.get("ISVALID"),
                    "server_name": workflow.get("SERVERNAME"),
                    "server_domain": workflow.get("SERVER_DOMAINNAME"),
                    "scheduler_name": workflow.get("SCHEDULERNAME"),
                    "suspend_on_error": workflow.get("SUSPEND_ON_ERROR"),
                    "attributes": _attributes(workflow),
                    "schedule": _schedule_info(workflow),
                    "task_instances": [
                        {
                            "name": inst.get("NAME"),
                            "task_name": inst.get("TASKNAME"),
                            "task_type": inst.get("TASKTYPE"),
                            "is_enabled": inst.get("ISENABLED"),
                        }
                        for inst in workflow.iterfind("TASKINSTANCE")
                    ],
                },
                element=workflow,
            ))

        for session in root.iterfind(".//SESSION"):
            extractions.append(_extraction(
                routed_file,
                "informatica_session",
                "execution_metadata",
                {
                    "name": session.get("NAME"),
                    "mapping_name": session.get("MAPPINGNAME"),
                    "is_valid": session.get("ISVALID"),
                    "sort_order": session.get("SORTORDER"),
                    "attributes": _attributes(session),
                    "extensions": [
                        {
                            "name": ext.get("NAME"),
                            "type": ext.get("TYPE"),
                            "subtype": ext.get("SUBTYPE"),
                            "instance_name": ext.get("SINSTANCENAME"),
                            "transformation_type": ext.get("TRANSFORMATIONTYPE"),
                            "attributes": _attributes(ext),
                        }
                        for ext in session.iterfind("SESSIONEXTENSION")
                    ],
                },
                element=session,
            ))

        for mapping in root.iterfind(".//MAPPING"):
            mapping_name = mapping.get("NAME")
            sources = []
            targets = []
            for instance in mapping.iterfind("INSTANCE"):
                name = instance.get("NAME")
                role = instance.get("TRANSFORMATION_TYPE") or instance.get("TYPE") or ""
                if name and _is_source_like(role):
                    sources.append(name)
                if name and _is_target_like(role):
                    targets.append(name)
            if sources and targets:
                extractions.append(_extraction(
                    routed_file,
                    "informatica_mapping_flow",
                    "lineage",
                    {
                        "name": mapping_name,
                        "operation": "MAPPING",
                        "source_table": sources[0],
                        "target_table": targets[0],
                    },
                    sources=sources,
                    targets=targets,
                    element=mapping,
                ))

        for connector in root.iterfind(".//CONNECTOR"):
            from_instance = connector.get("FROMINSTANCE")
            to_instance = connector.get("TOINSTANCE")
            from_field = connector.get("FROMFIELD")
            to_field = connector.get("TOFIELD")
            from_role = instance_roles.get(from_instance or "", connector.get("FROMINSTANCETYPE") or "")
            to_role = instance_roles.get(to_instance or "", connector.get("TOINSTANCETYPE") or "")

            sources = [from_instance] if from_instance and _is_source_like(from_role) else []
            targets = [to_instance] if to_instance and _is_target_like(to_role) else []
            payload = {
                "source_table": sources[0] if sources else None,
                "target_table": targets[0] if targets else None,
                "from_instance": from_instance,
                "from_field": from_field,
                "from_instance_type": from_role,
                "to_instance": to_instance,
                "to_field": to_field,
                "to_instance_type": to_role,
                "operation": "CONNECTOR",
                "column_mappings": [{
                    "source_column": _qualified(from_instance, from_field),
                    "target_column": _qualified(to_instance, to_field),
                    "transform": "DIRECT",
                }] if from_instance and from_field and to_instance and to_field else [],
            }
            extractions.append(_extraction(
                routed_file,
                "informatica_connector",
                "lineage",
                payload,
                sources=sources,
                targets=targets,
                element=connector,
            ))

        return extractions


def _extraction(
    routed_file: RoutedFile,
    source_type: str,
    element_type: str,
    payload: dict[str, Any],
    sources: list[str] | None = None,
    targets: list[str] | None = None,
    element: etree._Element | None = None,
) -> dict[str, Any]:
    extraction = {
        "extraction_id": f"infa_{uuid.uuid4().hex[:8]}",
        "source_type": source_type,
        "file_id": routed_file.file.file_id,
        "element_type": element_type,
        "payload": payload,
        "evidence_source": "lxml_informatica_powermart",
    }
    if sources:
        extraction["sources"] = sources
    if targets:
        extraction["targets"] = targets
    if element is not None and element.sourceline:
        extraction["line_start"] = element.sourceline
        extraction["line_end"] = _end_line(element)
    return extraction


def _tag(element: etree._Element) -> str:
    return etree.QName(element).localname.upper()


def _end_line(element: etree._Element) -> int:
    lines = [child.sourceline for child in element.iter() if child.sourceline]
    return max(lines) if lines else int(element.sourceline or 0)


def _fields(parent: etree._Element, field_tag: str) -> list[dict[str, str | None]]:
    return [
        {
            "name": field.get("NAME"),
            "datatype": field.get("DATATYPE"),
            "precision": field.get("PRECISION"),
            "scale": field.get("SCALE"),
            "port_type": field.get("PORTTYPE"),
            "expression": field.get("EXPRESSION"),
            "expression_type": field.get("EXPRESSIONTYPE"),
            "key_type": field.get("KEYTYPE"),
            "nullable": field.get("NULLABLE"),
            "description": field.get("DESCRIPTION"),
            "default_value": field.get("DEFAULTVALUE"),
            "group": field.get("GROUP"),
            "ref_field": field.get("REF_FIELD"),
            "is_sort_key": field.get("ISSORTKEY"),
            "sort_direction": field.get("SORTDIRECTION"),
        }
        for field in parent.iterfind(field_tag)
    ]


def _groups(parent: etree._Element) -> list[dict[str, str | None]]:
    return [
        {
            "name": group.get("NAME"),
            "type": group.get("TYPE"),
            "expression": group.get("EXPRESSION"),
            "description": group.get("DESCRIPTION"),
        }
        for group in parent.iterfind("GROUP")
    ]


def _table_attributes(parent: etree._Element) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for attr in parent.iterfind("TABLEATTRIBUTE"):
        name = attr.get("NAME")
        if name:
            attrs[name] = attr.get("VALUE") or ""
    return attrs


def _child_attributes(parent: etree._Element, tag: str) -> dict[str, str]:
    child = parent.find(tag)
    if child is None:
        return {}
    return {str(k): str(v) for k, v in child.attrib.items()}


def _attributes(parent: etree._Element) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for attr in parent.iterfind("ATTRIBUTE"):
        name = attr.get("NAME")
        if name:
            attrs[name] = attr.get("VALUE") or ""
    return attrs


def _schedule_info(parent: etree._Element) -> dict[str, str | None]:
    schedule = parent.find("SCHEDULEINFO")
    if schedule is None:
        return {}
    return {
        "schedule_type": schedule.get("SCHEDULETYPE"),
        "start_date": schedule.get("STARTDATE"),
        "start_time": schedule.get("STARTTIME"),
        "repeat_count": schedule.get("REPEATCOUNT"),
        "repeat_type": schedule.get("REPEATTYPE"),
    }


def _instance_roles(root: etree._Element) -> dict[str, str]:
    roles: dict[str, str] = {}
    for instance in root.iterfind(".//INSTANCE"):
        name = instance.get("NAME")
        role = instance.get("TRANSFORMATION_TYPE") or instance.get("TYPE")
        if name and role:
            roles[name] = role
    return roles


def _is_source_like(role: str) -> bool:
    return "source" in role.lower()


def _is_target_like(role: str) -> bool:
    return "target" in role.lower()


def _qualified(instance: str | None, field: str | None) -> str:
    if instance and field:
        return f"{instance}.{field}"
    return field or instance or ""
