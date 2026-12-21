*Note: the content of this repository is still under development.*

# DDS Interoperability Scenarios

## Purpose

This repository provides application interoperability scenarios for systems that use the Object Management Group (OMG) Data Distribution Service (DDS).

An increasing number of domain and application-layer standards and data models are being built on top of DDS. In general, these standards define:

* A set of data types and interfaces
* A set of DDS Topics that use those types
* A set of Request/Reply or RPC interfaces that use those types
* The Quality of Service (QoS) settings for DataWriters and DataReaders of those Topics
* Expected communication behavior between publishers and subscribers, requesters and repliers, or RPC clients and servers

The goal of this repository is to validate that independent implementations of those specifications interoperate correctly when built using different DDS vendor products.

These tests focus on **interoperability at the application level**, not on DDS specification conformance itself. They verify that applications using the same domain specification — but potentially different DDS implementations — can:

* Discover each other
* Match endpoints correctly
* Exchange data and invoke services successfully
* Preserve the semantic expectations of the specification (topics, types, and QoS behavior)

## Scope

This repository is intended for:

* Standards organizations defining DDS-based standards
* Vendors implementing those standards
* Integrators validating multi-vendor deployments
* Conformance and interoperability test events

This is not a test of a specific DDS specification. Rather, it tests the DDS features (often spanning multiple DDS-related specifications) that are required by a higher-level application scenario or domain specification.

## Repository Organization

The repository contains subdirectories for each application-layer standard that uses DDS-based communication.

```
  <app_standard-1>/
  <app_standard-2>/
  <app_standard-3>/
```

Each application-layer standard directory contains one or more interoperability scenarios derived from that specification.

A scenario typically includes:

* The DDS Topics defined by the specification
* The associated data types
* The required QoS settings for writers and readers
* A test mechanism that validates communication and behavior

The internal structure of each specification directory may differ, because:

* Some specifications define types using OMG IDL
* Others may define types via XML, JSON, or other mechanisms
* Some rely on static type generation, while others use dynamic type discovery
* The testing mechanism may vary depending on the specification’s requirements

What is common across all specifications is the objective:
to validate that applications built according to the same specification interoperate correctly when built using different DDS implementations.

## Interoperability Model
Each scenario generally exercises the following pattern:

1. A producing application creates DataWriters for the Topics, Requesters, or RPC Clients, using the specified data types and QoS.
2. A consuming application creates matching DataReaders, Repliers, or Servers using the required types and QoS.
3. The test verifies that:

   * Endpoint matching occurs as expected
   * Data is successfully delivered
   * Request/Reply and RPC services are successfully invoked and replied to
   * Data contents are correct
   * Required QoS behavior is observed

The DDS implementation used by the producing and consuming applications may differ. Successful completion demonstrates interoperability at the specification level.

## Intended Outcome

This repository can serve as a practical validation layer between domain specifications and DDS middleware implementations:

* Standards bodies can validate that their DDS usage is well-defined and interoperable.
* Vendors can verify compatibility with other DDS implementations.
* System integrators gain confidence in multi-vendor deployments.
