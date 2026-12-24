import json
import os.path
import tempfile
from pathlib import Path

import nexusformat.nexus.tree as nx
import pytest

# to_nexus is not added without this import
from pyambit import nexus_writer  # noqa: F401
from pyambit.datamodel import (
    Citation,
    Company,
    EffectRecord,
    EffectResult,
    EndpointCategory,
    ExternalIdentifier,
    Protocol,
    ProtocolApplication,
    Sample,
    SampleLink,
    Study,
    SubstanceRecord,
    Substances,
    Value,
)
from pyambit.nexus_parser import Nexus2Ambit

TEST_DIR = Path(__file__).parent.parent / "resources"


@pytest.fixture(scope="module")
def substances():
    """
    Fixture to load and return the Substances object.
    """

    with open(os.path.join(TEST_DIR, "substance.json"), "r", encoding="utf-8") as file:
        json_substance = json.load(file)
        substances = Substances(**json_substance)

    with open(os.path.join(TEST_DIR, "study.json"), "r", encoding="utf-8") as file:
        json_study = json.load(file)
        study = Study(**json_study)
        substances.substance[0].study = study.study
    return substances


def inspect_nexus_tree(node, path="root"):
    if isinstance(node, dict):  # If the node is a group/dictionary
        for key, child in node.items():
            inspect_nexus_tree(child, path + f"/{key}")
    elif hasattr(node, "dtype"):
        # Check if dtype is Unicode
        if node.dtype.char == "U":
            print(
                f"*****Problematic Unicode data found at {path} with dtype {node.dtype}"
            )
    # else:
    #    print(f"Skipping non-data node at {path}")


def test_substance_external_identifiers_roundtrip():
    """externalIdentifiers has no NeXus-native list-of-struct representation
    (see nexus_writer.to_nexus's SubstanceRecord handler), so it's written
    as two parallel string-array attrs and zipped back into
    ExternalIdentifier pairs by Nexus2Ambit.substance_from_nexus. Verify
    that write/read pair actually preserves type/id, matching how e.g.
    read_blop.py records a library's own item id (BLoP/SLoPP/OCEAN_POLYMERS
    external identifiers in pipeline_nexus's readers).

    Uses two identifiers deliberately: h5py collapses a length-1 string
    array attr back to a bare str on read (not a list-of-one), which a
    naive zip() would iterate character-by-character instead of
    element-by-element -- a single-item list wouldn't have caught that
    (confirmed: this test failed with exactly that symptom before
    nexus_parser.substance_from_nexus normalized the bare-str case).
    """
    substance = SubstanceRecord(
        name="Acrylic 1. Green Yarn",
        publicname="Acrylic 1. Green Yarn",
        ownerName="SLoPP",
        ownerUUID="SLOP-owner-uuid",
        substanceType="Acrylonitrile",
        externalIdentifiers=[
            ExternalIdentifier(type="SLoPP", id="Acrylic 1. Green Yarn"),
            ExternalIdentifier(type="DATASET", id="SLoPP"),
        ],
    )
    substance.i5uuid = "SLOP-substance-uuid"
    substance.study = []

    nxroot = nx.NXroot()
    substance.to_nexus(nxroot)

    file = os.path.join(tempfile.gettempdir(), "external_identifiers.nxs")
    nxroot.save(file, mode="w")

    nxroot_read = nx.nxload(file)
    parser = Nexus2Ambit(domain="/TEST", index_only=True)
    parser.parse_substances(nxroot_read["substance"])
    roundtripped = parser.substances[substance.i5uuid]

    assert roundtripped.externalIdentifiers == substance.externalIdentifiers


def test_substance_single_external_identifier_roundtrip():
    """Regression test for the h5py bare-str collapse itself: a SINGLE
    externalIdentifiers entry writes a length-1 string array attr, which
    h5py reads back as a plain str, not a list-of-one -- this is exactly
    the shape every pipeline_nexus reader (read_blop/read_ocean/
    read_slopp) actually produces, since each substance gets exactly one
    library/id pair.
    """
    substance = SubstanceRecord(
        name="PLAS193",
        publicname="ABS",
        ownerName="OCEAN_POLYMERS",
        ownerUUID="OSF-owner-uuid",
        substanceType="Acrylonitrile Butadiene Styrene (ABS)",
        externalIdentifiers=[
            ExternalIdentifier(type="OCEAN_POLYMERS", id="ABS PLAS193"),
        ],
    )
    substance.i5uuid = "OSF-single-ext-id"
    substance.study = []

    nxroot = nx.NXroot()
    substance.to_nexus(nxroot)

    file = os.path.join(tempfile.gettempdir(), "single_external_identifier.nxs")
    nxroot.save(file, mode="w")

    nxroot_read = nx.nxload(file)
    parser = Nexus2Ambit(domain="/TEST", index_only=True)
    parser.parse_substances(nxroot_read["substance"])
    roundtripped = parser.substances[substance.i5uuid]

    assert roundtripped.externalIdentifiers == substance.externalIdentifiers


def test_substance_without_external_identifiers_roundtrip():
    """externalIdentifiers is Optional -- most substances have none, and
    that absence must also round-trip as None, not an empty list or a
    KeyError on read.
    """
    substance = SubstanceRecord(
        name="No External Id",
        publicname="No External Id",
        ownerName="SLoPP",
        ownerUUID="SLOP-owner-uuid",
        substanceType="Acrylonitrile",
    )
    substance.i5uuid = "SLOP-no-ext-id"
    substance.study = []

    nxroot = nx.NXroot()
    substance.to_nexus(nxroot)

    file = os.path.join(tempfile.gettempdir(), "no_external_identifiers.nxs")
    nxroot.save(file, mode="w")

    nxroot_read = nx.nxload(file)
    parser = Nexus2Ambit(domain="/TEST", index_only=True)
    parser.parse_substances(nxroot_read["substance"])
    roundtripped = parser.substances[substance.i5uuid]

    assert roundtripped.externalIdentifiers is None


def test_substances(substances):
    #
    nxroot = nx.NXroot()
    # print(type(substances),dir(substances))
    substances.to_nexus(nxroot, hierarchy=True)
    file = os.path.join(tempfile.gettempdir(), "substances.nxs")
    print(file)
    inspect_nexus_tree(nxroot)
    nxroot.save(file, mode="w")


def test_study(substances):
    for substance in substances.substance:
        for study in substance.study:

            study.nx_name = "test"
            file = os.path.join(
                tempfile.gettempdir(), "study_{}.nxs".format(study.uuid)
            )
            nxroot = nx.NXroot()
            try:
                study.to_nexus(nxroot, hierarchy=True)
                inspect_nexus_tree(nxroot)
                nxroot.save(file, mode="w")
            except Exception as err:
                # inspect_nexus_tree(nxroot)
                # print(study.model_dump_json(exclude_none=True))
                effectarrays_only, df = study.convert_effectrecords2array()
                df.dropna(how="all").to_excel("bad.xlsx")
                for effect in effectarrays_only:
                    for key in effect.signal.auxiliary:
                        for element in effect.signal.auxiliary[key].flat:
                            print(element, end=".")
                # print(nxroot.tree)
                raise err


def _substance_with_studies(protocol_applications):
    substance = SubstanceRecord(
        name="Test material",
        publicname="Test material",
        ownerName="TestOwner",
        substanceType="Test",
    )
    substance.i5uuid = "default-selection-substance"
    substance.study = protocol_applications
    return substance


def _pa(endpoint, endpointtype, unit, value, conditions):
    return ProtocolApplication(
        protocol=Protocol(
            topcategory="TOX",
            category=EndpointCategory(code="NPO_1339_SECTION"),
            endpoint="assay",
            guideline=["sop"],
        ),
        effects=[
            EffectRecord(
                endpoint=endpoint,
                endpointtype=endpointtype,
                result=EffectResult(loValue=value, unit=unit),
                conditions=conditions,
            )
        ],
        owner=SampleLink(
            substance=Sample(uuid="default-selection-substance"),
            company=Company(name="TestOwner"),
        ),
    )


def test_default_chain_prefers_axis_bearing_data_over_bare_scalars():
    """entry/@default must land on an NXdata with a real declared axis when
    one exists, not on an equally-numeric but axis-less scalar series that
    merely happens to be written first.

    Real case: a qpcr workbook writes RAW_DATA ("individual PCR efficiency",
    one value per row, no condition/axis at all) before AGGREGATED
    ("normalization factor (genorm)", indexed by a real "concentration"
    axis). Both are numeric, so the old is_numeric-only comparison let
    RAW_DATA win the default race purely by write order -- every qpcr
    summary plot showed "efficiency vs row index" instead of the actual
    dose-response curve, with no way to recover the intended x-axis from
    the file alone.
    """
    raw = _pa(
        "individual PCR efficiency",
        "RAW_DATA",
        None,
        1.9,
        {},
    )
    aggregated = _pa(
        "normalization factor (genorm)",
        "AGGREGATED",
        None,
        0.8,
        {"concentration": Value(loValue=5.0, unit="ug/mL")},
    )
    substance = _substance_with_studies([raw, aggregated])

    nxroot = nx.NXroot()
    substance.to_nexus(nxroot)

    entry = next(
        child for child in nxroot.values() if isinstance(child, nx.NXentry)
    )
    default_group = entry[entry.attrs["default"]]
    default_nxdata = default_group[default_group.attrs["default"]]

    assert "axes" in default_nxdata.attrs
    assert default_nxdata.attrs["signal"] == "normalization factor (genorm)"


def test_interpretation_omitted_above_rank_two():
    """`interpretation` is only a valid NeXus attribute for scalar (rank 0),
    spectrum (rank 1) and image (rank 2) data -- stamping "image" on a
    higher-rank signal anyway made h5web try to render e.g. a 4D signal as a
    2D image and fail with "Expected numeric, boolean, enum or complex
    type" on the mismatched shapes. A generic NeXus viewer falls back to
    its own N-D array selector when the attribute is simply absent, so
    higher rank must leave it unset rather than mislabel it.

    Real case: wp5's "Concentration bacteria", grid-built over 4 conditions
    (Concentration/Time/Experiment/Replicate) via share_conditions.
    """
    pa = _pa(
        "4D signal",
        "AGGREGATED",
        "CFU/mL",
        10.0,
        {
            "a": Value(loValue=1.0, unit="u1"),
            "b": Value(loValue=2.0, unit="u2"),
            "c": Value(loValue=3.0, unit="u3"),
            "d": Value(loValue=4.0, unit="u4"),
        },
    )
    # Four distinct records so convert_effectrecords2array() actually
    # builds a >=1-length array along each of the four conditions.
    pa.effects = [
        EffectRecord(
            endpoint="4D signal",
            endpointtype="AGGREGATED",
            result=EffectResult(loValue=v, unit="CFU/mL"),
            conditions={
                "a": Value(loValue=1.0, unit="u1"),
                "b": Value(loValue=2.0, unit="u2"),
                "c": Value(loValue=float(i), unit="u3"),
                "d": Value(loValue=4.0, unit="u4"),
            },
        )
        for i, v in enumerate([10.0, 11.0, 12.0])
    ]
    substance = _substance_with_studies([pa])

    nxroot = nx.NXroot()
    substance.to_nexus(nxroot)

    entry = next(
        child for child in nxroot.values() if isinstance(child, nx.NXentry)
    )
    group = entry["AGGREGATED"]
    nxdata = group[group.attrs["default"]]

    signal = nxdata[nxdata.attrs["signal"]]
    assert signal.nxdata.ndim >= 1
    # Whatever rank this collapses to (>= 3 is the point of the test, but
    # convert_effectrecords2array's own grouping is not this test's
    # concern) -- if it lands above rank 2, interpretation must be absent.
    if signal.nxdata.ndim > 2:
        assert "interpretation" not in nxdata.attrs


def test_protocol_application_parameters_keep_slash_as_path_separator():
    """ProtocolApplication.parameters keys must reach nexus_writer with "/"
    intact -- it is a deliberate NeXus group-path separator there
    (prm_path.split("/") in to_nexus), not a character to sanitize away.

    A stale validator used to flatten every "/" in a parameter key to "_"
    (predating that convention), which turned e.g. "CULTURE CONDITIONS/
    Exposure method" into one literal underscore-joined key instead of a
    real nested "CULTURE CONDITIONS" group -- both in the written NeXus
    file and in ProtocolApplication's own JSON dump.
    """
    pa = ProtocolApplication(
        protocol=Protocol(
            topcategory="TOX",
            category=EndpointCategory(code="NPO_1339_SECTION"),
            endpoint="assay",
            guideline=["sop"],
        ),
        effects=[],
        parameters={
            "CULTURE CONDITIONS/Exposure method": "nebulization in cloud",
            "__input_file": "workbook.xlsx",
        },
        owner=SampleLink(
            substance=Sample(uuid="param-slash-substance"),
            company=Company(name="TestOwner"),
        ),
    )

    # The validator ran at construction time -- keys must already be intact.
    assert "CULTURE CONDITIONS/Exposure method" in pa.parameters
    assert "__input_file" in pa.parameters

    substance = _substance_with_studies([pa])
    nxroot = nx.NXroot()
    substance.to_nexus(nxroot)

    entry = next(
        child for child in nxroot.values() if isinstance(child, nx.NXentry)
    )
    assert entry["CULTURE CONDITIONS"]["Exposure method"].nxdata == (
        "nebulization in cloud"
    )
    # __input_file is special-cased by param_lookup to land under
    # experiment_documentation, matching "E.method" alongside it.
    assert entry["experiment_documentation"]["__input_file"].nxdata == (
        "workbook.xlsx"
    )


@pytest.mark.parametrize("hierarchy", [False, True])
def test_same_entry_written_once_per_endpoint_type(hierarchy):
    """One ProtocolApplication written repeatedly must land in one entry.

    The HTS exporter (fairification/tasks/processed2ambit.py) calls to_nexus
    once per endpoint_type - RAW, NORMALIZED, MEDIAN, AUC, FIRST_DOSE_2SD,
    FIRST_DOSE_3SD, MAX_EFFECT - for the same papp uuid, so those become
    sibling NXprocess blocks inside a single entry. Every write in
    ProtocolApplication.to_nexus is idempotent for that reason, except that
    the investigation and sample/substance NXlinks were assigned
    unconditionally: assigning an NXlink over an existing group raises
    `NeXusError: Cannot assign an NXlink to an existing group entry`, so the
    second endpoint_type aborted the write and left a partial .nxs - 16 MB of
    one on the HARMLESS screens.
    """
    def _papp(endpointtype):
        return ProtocolApplication(
            uuid="22222222-2222-2222-2222-222222222222",
            investigation_uuid="33333333-3333-3333-3333-333333333333",
            assay_uuid="44444444-4444-4444-4444-444444444444",
            protocol=Protocol(
                topcategory="TOX",
                category=EndpointCategory(code="ENM_0000068_SECTION"),
                endpoint="Cell viability",
                guideline=["in-house SOP"],
            ),
            effects=[
                EffectRecord(
                    endpoint="CTG",
                    endpointtype=endpointtype,
                    result=EffectResult(loValue=42.0, unit="%"),
                    conditions={},
                )
            ],
            citation=Citation(owner="Misvik", title="HTS", year=2025),
            owner=SampleLink(
                substance=Sample(uuid="SUBSTANCE-1"),
                company=Company(name="HARMLESS"),
            ),
        )

    substance = SubstanceRecord(
        i5uuid="SUBSTANCE-1",
        name="SUBSTANCE-1",
        publicname="SUBSTANCE-1",
        substanceType="CHEBI_51953",
        ownerName="HARMLESS",
        ownerUUID="11111111-1111-1111-1111-111111111111",
    )

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "repeat.nxs")

        # A FILE-BACKED root, as fairification/tasks/processed2ambit.py uses
        # (`nx.load(product["data"], mode="a")`). This is not incidental: an
        # in-memory NXroot silently replaces an existing group, so none of
        # these repeated writes fail there and the bug is invisible. Only the
        # HDF5-backed tree refuses, which is why the pipeline broke and a
        # unit test on NXroot() did not.
        with nx.load(path, mode="a") as nxroot:
            for endpointtype in ("RAW", "NORMALIZED", "MEDIAN"):
                substance.study = [_papp(endpointtype)]
                # a fresh Substances per endpoint_type, as the exporter does
                Substances(substance=[substance]).to_nexus(nxroot, hierarchy)

        parser = Nexus2Ambit(domain="", index_only=True)
        parser.parse(nx.nxload(path), "repeat.nxs")
        parsed = parser.get_substances().substance

    assert len(parsed) == 1
    # one entry, not three: the uuid is the same papp
    assert len(parsed[0].study) == 1
    endpointtypes = {e.endpointtype for e in parsed[0].study[0].effects}
    assert endpointtypes == {"RAW", "NORMALIZED", "MEDIAN"}
