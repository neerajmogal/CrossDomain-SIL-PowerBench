# Experimental data and technical references

The public candidate contains no raw experimental material. Its default tests
use synthetic input and expected-output fixtures. The numbers below are
project-derived comparisons against third-party measurements. The candidate
does not automate downloads or depend on an account.

## Oxford

David A. Howey and Christoph R. Birkl (2017), *Oxford Battery Degradation
Dataset 1*, University of Oxford, Version 1, DOI 10.5287/bodleian:KO2kdmYGg.
The University of Oxford laboratory collected the measurements on eight
Kokam lithium-ion pouch cells. The archive identifies the database licence
as ODbL 1.0. The source README retained with the project specifies DbCL 1.0
for database contents. Raw or derived database distribution requires a
separate review of attribution and applicable share-alike obligations.
[Oxford dataset](https://ora.ox.ac.uk/objects/uuid%3A03ba4b01-cfed-46d3-9b1a-7d4a7bdf6fac) ·
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) ·
[DbCL 1.0](https://opendatacommons.org/licenses/dbcl/1-0/)

The dataset also cites Christoph R. Birkl (2017), *Diagnosis and Prognosis
of Degradation in Lithium-Ion Batteries*, PhD thesis, University of Oxford.
[Oxford thesis record](https://ora.ox.ac.uk/objects/uuid%3A7d8ccb9c-1469-4209-9995-5871fc908b54)

The project used Cell 1 initial slow discharge as the 41-knot loaded-voltage
calibration curve and compared Cell 2 initial slow discharge. With the Cell 2
endpoint used to normalize its own capacity, time-weighted RMSE is 13.725 mV
and peak is 118.137 mV. Transferring Cell 1 capacity gives 15.799 mV and
176.215 mV. The reported capacity-transfer exhibit uses the latter. These
are loaded-voltage comparisons with operational SOC coordinates.

## Samsung

Phillip Kollmeyer and Michael Skells (2020), *Samsung INR21700 30T 3Ah Li-ion
Battery Data*. Mendeley Data, Version 1, DOI 10.17632/9xyvy2njj3.1, CC BY 4.0.
For separate authorized research, use the published Version 1 catalogue,
review its README and terms, and document provenance for the chosen C/20,
capacity, HPPC and drive-cycle records before use. McMaster University
collected these measurements. The project's four local input files carry
the owner's official V1 download attestation and locally recorded hashes.
An earlier unversioned inventory reported allocated V2 metadata. The
published V1 record and local attestation provide distinct evidence.
Project processing exported channels, normalized units and defined pulse
segments without changing original files. The public package supplies
aggregate results only. CC BY 4.0 permits sharing and adaptation under
its terms, including attribution and indicating changes.
[Published V1 catalogue](https://data.mendeley.com/datasets/9xyvy2njj3/1) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

The original candidate was selected from calibration/diagnostics, frozen,
then evaluated on the independent UDDS voltage trace. It failed its limits.
Known HPPC diagnostics, including pulse 399, investigate errors and are
separate from that independent evaluation. The publication package includes
no raw traces, waveform previews of reserved profiles, fitted coefficients
or reconstruction instructions for protected data. The engineering models
in the package use synthetic parameters.

## Method references

- Thomas R. B. Grandjean, Andrew McGordon and Paul A. Jennings (2017),
  *Structural Identifiability of Equivalent Circuit Models for Li-Ion Batteries*.
  The project implementation and practical identification are separate
  from the published methods. [DOI 10.3390/en10010090](https://doi.org/10.3390/en10010090)
- A. Barai, K. Uddin, W. D. Widanage, A. McGordon and P. Jennings (2018),
  *A study of the influence of measurement timescale
  on internal resistance characterisation methodologies for lithium-ion cells*.
  [DOI 10.1038/s41598-017-18424-5](https://doi.org/10.1038/s41598-017-18424-5)
- Monotone cubic interpolation background for the historical OCV revision:
  F. N. Fritsch and J. Butland (1984), *A Method for Constructing Local
  Monotone Piecewise Cubic Interpolants*. [DOI 10.1137/0905021](https://doi.org/10.1137/0905021)
- HPPC and test methodology: Jon P. Christopherson (2015), Idaho National Laboratory,
  *Battery Test Manual For Electric Vehicles*, Rev. 3, INL/EXT-15-34184.
  Use the original dataset protocol when interpreting actual measurements.
  [U.S. Department of Energy technical report](https://www.osti.gov/servlets/purl/1186745)
- Modeling tools: the historical MIL work used MATLAB and Simulink APIs
  in the recorded R2026b environment. [MathWorks documentation](https://www.mathworks.com/help/)

The synthetic circuit source applies established charge conservation, Ohm's
law and Kirchhoff's laws. The original code, models and analyses are separate
from the external measurements and the cited method literature.
