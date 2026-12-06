Testing
=======

.. code-block:: bash

   pixi run test

Recordings of ONCat responses
-----------------------------

The widgets read the runs of an experiment from ONCat. The tests do not sign in to ONCat. They replay recordings of
real ONCat responses, which are kept in ``tests/data/oncat``, through the agents of ``pyoncatng.core.records``:

* the ``recorded_agent`` fixture patches ``pyoncatng.core.service.build_agent`` with a ``RecordedAgent`` that
  answers ``Run.list`` from the recordings. A request without a recording raises ``RecordingNotFoundError``.
* the ``fake_agent`` fixture patches it with a scriptable ``FakeAgent``, for the tests that need a run without
  statistics, a failure of the sign-in, or any other case that no recording holds.

The recording of SNS USANS IPTS-38077 holds the 104 runs of that experiment, with ``datafiles.raw.metadata`` and
``datafiles.raw.statistics``. It matches the recording of the same experiment that ``pyoncatng`` publishes.

Making a recording
~~~~~~~~~~~~~~~~~~

A recording is made with the ``record-oncat`` task. For example, the recording of IPTS-38077 is made with:

.. code-block:: bash

   pixi run record-oncat SNS USANS IPTS-38077

The task signs in to ONCat with the device flow, which needs an ONCat account and a browser, downloads the runs of
the experiment, and writes them to ``tests/data/oncat``. The name of the file is a digest of the facility, the
instrument and the experiment, so the experiment is not obvious from a listing of the directory. Recording an
experiment again replaces its file, and every version stays in the history of the repository, so an experiment is
recorded again only when needed.

The task signs in with the ``[login.oncat]`` settings of ``~/.pyoncatng/configuration.ini``, not with
``tests/data/configuration.ini``, which only serves the tests. ``pyoncatng`` creates that file from its template when
it is first used, and the default ``oncat_url`` is ``https://oncat.ornl.gov``.

The recorder leaves out the ``user<n>`` entries, which hold the names and the user IDs of the team of the experiment.
``tests/test_recordings.py`` checks that every recording in ``tests/data/oncat`` reads, has runs, and holds no
``user<n>`` entry.
